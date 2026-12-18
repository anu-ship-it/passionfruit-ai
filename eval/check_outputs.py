"""Fail-fast integrity checks for the four required CSV deliverables.

Run after the pipelines: python -m eval.check_outputs
"""
import pandas as pd

from src import config, db


def _read(name: str, required: list[str]) -> pd.DataFrame:
    path = config.OUT / name
    if not path.exists():
        raise FileNotFoundError(f"Required output missing: {path}")
    frame = pd.read_csv(path, dtype=str, keep_default_na=False)
    missing = sorted(set(required) - set(frame.columns))
    if missing:
        raise ValueError(f"{name} missing required columns: {', '.join(missing)}")
    return frame


def _require(condition: bool, message: str, failures: list[str]) -> None:
    if not condition:
        failures.append(message)


def _dates_valid(values: pd.Series) -> bool:
    nonblank = values[values.str.strip().ne("")]
    return pd.to_datetime(nonblank, errors="coerce").notna().all()


def main() -> None:
    failures = []
    asks = _read("t3_asks.csv", [
        "msg_id", "ask_no", "ask_type", "in_sow", "due_date",
        "duplicate_of_task", "urgent", "reason",
    ])
    commitments = _read("t3_commitments.csv", [
        "call_id", "commitment_no", "owner_side", "commitment", "due_date",
    ])
    reports = _read("t4_reports.csv", ["report_id", "issue_id", "issue_title", "issue_type"])
    issues = _read("t4_issues.csv", [
        "issue_id", "issue_title", "issue_type", "report_count", "clients_affected",
        "mrr_affected", "fix_id", "possible_regression",
    ])

    messages_src = db.load("t3_intake", "messages")
    calls_src = db.load("t3_intake", "call_transcripts")
    reports_src = db.load("t4_bugs", "slack_reports")
    clients_src = db.load("t4_bugs", "clients")
    fixes_src = db.load("t4_bugs", "shipped_fixes")

    _require(not asks.duplicated(["msg_id", "ask_no"]).any(),
             "Duplicate (msg_id, ask_no) keys in t3_asks.csv", failures)
    _require(set(asks["msg_id"]).issubset(set(messages_src["msg_id"].astype(str))),
             "t3_asks.csv contains unknown message IDs", failures)
    ask_counts = asks.groupby("msg_id")["ask_no"].nunique()
    _require(set(messages_src["msg_id"].astype(str)).issubset(set(ask_counts.index)),
             "One or more source messages have no extracted ask row", failures)
    _require(set(asks["ask_type"]).issubset(config.ASK_TYPES),
             "t3_asks.csv contains an invalid ask_type", failures)
    _require(set(asks["in_sow"]).issubset({"in", "out", "n/a", ""}),
             "t3_asks.csv contains an invalid in_sow value", failures)
    _require(set(asks["urgent"].str.lower()).issubset({"true", "false"}),
             "t3_asks.csv contains a non-boolean urgent value", failures)
    _require(_dates_valid(asks["due_date"]), "t3_asks.csv contains an invalid due_date", failures)

    _require(not commitments.duplicated(["call_id", "commitment_no"]).any(),
             "Duplicate (call_id, commitment_no) keys in t3_commitments.csv", failures)
    _require(set(commitments["call_id"]).issubset(set(calls_src["call_id"].astype(str))),
             "t3_commitments.csv contains unknown call IDs", failures)
    _require(set(commitments["owner_side"]).issubset({"agency", "client", ""}),
             "t3_commitments.csv contains an invalid owner_side", failures)
    _require(_dates_valid(commitments["due_date"]),
             "t3_commitments.csv contains an invalid due_date", failures)

    source_report_ids = set(reports_src["report_id"].astype(str))
    assigned_report_ids = set(reports["report_id"])
    issue_ids = set(issues["issue_id"])
    _require(not issues.duplicated(["issue_id"]).any(),
             "Duplicate issue_id rows in t4_issues.csv", failures)
    _require(not reports.duplicated(["report_id", "issue_id"]).any(),
             "Duplicate (report_id, issue_id) assignments in t4_reports.csv", failures)
    _require(assigned_report_ids == source_report_ids,
             "Every source bug report must appear in t4_reports.csv at least once", failures)
    _require(set(reports["issue_id"]).issubset(issue_ids | {"UNASSIGNED"}),
             "t4_reports.csv refers to an unknown issue_id", failures)
    _require(set(issues["issue_type"]).issubset(config.ISSUE_TYPES),
             "t4_issues.csv contains an invalid issue_type", failures)
    _require(set(issues["possible_regression"].str.lower()).issubset({"true", "false"}),
             "t4_issues.csv contains a non-boolean possible_regression value", failures)
    _require(set(reports.loc[reports["issue_id"] != "UNASSIGNED", "issue_type"])
             .issubset(config.ISSUE_TYPES),
             "Assigned report rows contain an invalid issue_type", failures)
    issue_details = issues.set_index("issue_id")[["issue_title", "issue_type"]].to_dict("index")
    for issue_id, group in reports[reports["issue_id"] != "UNASSIGNED"].groupby("issue_id"):
        expected = issue_details.get(issue_id, {})
        _require(
            group["issue_title"].eq(expected.get("issue_title")).all()
            and group["issue_type"].eq(expected.get("issue_type")).all(),
            f"{issue_id}: report assignment metadata differs from issue summary", failures,
        )

    assignment_counts = reports[reports["issue_id"] != "UNASSIGNED"].groupby(
        "issue_id"
    )["report_id"].nunique()
    expected_counts = issues.set_index("issue_id")["report_count"].astype(int)
    _require(assignment_counts.reindex(expected_counts.index, fill_value=0).equals(expected_counts),
             "Issue report_count does not match distinct report assignments", failures)

    client_matches = _read(
        "t4_client_matches_debug.csv", ["report_id", "client_ids", "flags"]
    )
    _require(not client_matches.duplicated(["report_id"]).any(),
             "Duplicate report IDs in client-match debug output", failures)
    client_ids_by_report = {
        row.report_id: set(filter(None, row.client_ids.split(";")))
        for row in client_matches.itertuples(index=False)
    }
    _require(set(client_ids_by_report) == source_report_ids,
             "Client-match debug rows do not cover every source report exactly once", failures)
    client_mrr = {
        str(client_id): float(mrr)
        for client_id, mrr in zip(clients_src["client_id"], clients_src["mrr_usd"])
    }
    reported_client_ids = set().union(*client_ids_by_report.values()) if client_ids_by_report else set()
    _require(reported_client_ids.issubset(client_mrr),
             "Client-match debug output contains unknown client IDs", failures)
    for issue in issues.itertuples(index=False):
        linked_reports = reports.loc[reports["issue_id"] == issue.issue_id, "report_id"]
        affected = set().union(*(
            client_ids_by_report.get(report_id, set()) for report_id in linked_reports
        )) if len(linked_reports) else set()
        expected_mrr = round(sum(client_mrr[cid] for cid in affected if cid in client_mrr), 2)
        _require(int(issue.clients_affected) == len(affected),
                 f"{issue.issue_id}: clients_affected does not match matched report clients", failures)
        _require(abs(float(issue.mrr_affected) - expected_mrr) < 0.01,
                 f"{issue.issue_id}: mrr_affected does not match distinct-client MRR", failures)

    fix_ids = set(fixes_src["fix_id"].astype(str))
    _require(set(issues.loc[issues["fix_id"].ne(""), "fix_id"]).issubset(fix_ids),
             "t4_issues.csv refers to a fix absent from shipped_fixes", failures)
    fix_dates = dict(zip(
        fixes_src["fix_id"].astype(str),
        pd.to_datetime(fixes_src["shipped_at"], utc=True, errors="coerce"),
    ))
    report_dates = dict(zip(
        reports_src["report_id"].astype(str),
        pd.to_datetime(reports_src["posted_at"], utc=True, errors="coerce"),
    ))
    for issue in issues.itertuples(index=False):
        linked_reports = reports.loc[reports["issue_id"] == issue.issue_id, "report_id"]
        fix_date = fix_dates.get(issue.fix_id)
        expected_regression = bool(
            issue.fix_id and fix_date is not None and pd.notna(fix_date)
            and any(
                report in report_dates and pd.notna(report_dates[report])
                and report_dates[report] > fix_date
                for report in linked_reports
            )
        )
        output_regression = issue.possible_regression.strip().lower() in {"true", "1", "yes", "t"}
        _require(output_regression == expected_regression,
                 f"{issue.issue_id}: possible_regression does not match source/fix dates", failures)

    if len(issues):
        numeric_mrr = pd.to_numeric(issues["mrr_affected"], errors="coerce")
        numeric_count = pd.to_numeric(issues["report_count"], errors="coerce")
        _require(numeric_mrr.notna().all() and numeric_count.notna().all(),
                 "Issue impact totals must be numeric", failures)
        ranked = list(zip(numeric_mrr, numeric_count))
        _require(ranked == sorted(ranked, reverse=True),
                 "Issues are not ranked by MRR descending, then report count", failures)

    if failures:
        for failure in failures:
            print(f"FAIL: {failure}")
        raise SystemExit(f"{len(failures)} output integrity check(s) failed")

    print(
        f"PASS: {len(asks)} asks, {len(commitments)} commitments, "
        f"{len(reports)} report assignments across {len(source_report_ids)} reports, "
        f"{len(issues)} issues. Required schemas, IDs, dates, types, impact totals, "
        "and ranking checks succeeded."
    )


if __name__ == "__main__":
    main()
