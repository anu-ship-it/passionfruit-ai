"""Task 4 end to end. Run: python -m src.t4.run

Writes out/t4_reports.csv, out/t4_issues.csv, plus debug files with client matches,
flags and late reports.
"""
import pandas as pd

from .. import config, db
from . import rank
from .clients import match_clients
from .cluster import group_reports


def main() -> None:
    reports = db.load("t4_bugs", "slack_reports")
    clients = db.load("t4_bugs", "clients")
    fixes = db.load("t4_bugs", "shipped_fixes")
    reports["report_id"] = reports["report_id"].astype(str)

    cmap = {r.report_id: match_clients(r.text, clients) for r in reports.itertuples()}
    issues = group_reports(reports, fixes)
    reports_out, issues_out, debug = rank.build(issues, reports, cmap, clients, fixes)

    config.OUT.mkdir(exist_ok=True)
    reports_out.to_csv(config.OUT / "t4_reports.csv", index=False)
    issues_out.to_csv(config.OUT / "t4_issues.csv", index=False)
    debug.to_csv(config.OUT / "t4_issues_debug.csv", index=False)
    pd.DataFrame([{"report_id": k, "client_ids": ";".join(map(str, v[0])),
                   "flags": ";".join(v[1])} for k, v in cmap.items()]
                 ).to_csv(config.OUT / "t4_client_matches_debug.csv", index=False)

    unmatched = sum(1 for v in cmap.values() if not v[0])
    print(f"{len(reports)} reports -> {len(issues_out)} issues; "
          f"{unmatched} reports with no client matched; "
          f"{int((reports_out['issue_id'] == 'UNASSIGNED').sum())} unassigned")


if __name__ == "__main__":
    main()
