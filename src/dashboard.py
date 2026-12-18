"""Interactive, read-only dashboard for generated Task 3 and Task 4 outputs.

Run with: streamlit run src/dashboard.py
"""
import json
import sys
from pathlib import Path

import pandas as pd
import streamlit as st

PROJECT_ROOT = str(Path(__file__).resolve().parents[1])
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from src import config, db


st.set_page_config(
    page_title="Passionfruit | Ops Radar",
    page_icon="◉",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown(
    """
    <style>
    :root { --ink:#18312e; --muted:#6b7b76; --line:#e2e9e4; --paper:#f2f6f3; --green:#16836b; --deep:#0f4e42; }
    html, body, [class*="css"] { font-family:Inter,Arial,sans-serif; color:var(--ink); }
    .stApp { background:var(--paper); }
    [data-testid="stHeader"] { background:transparent; }
    [data-testid="stSidebar"] { background:linear-gradient(180deg,#0c6552 0%,#104438 100%); border-right:1px solid #236b5c; }
    [data-testid="stSidebar"] * { color:#edf8f2; }
    [data-testid="stSidebar"] [data-testid="stMarkdownContainer"] p { color:#c1ddd2; }
    [data-testid="stSidebar"] hr { border-color:#4b8274; }
    [data-testid="stSidebar"] [data-testid="stRadio"] label { border-radius:10px; padding:7px 9px; }
    [data-testid="stSidebar"] [data-testid="stRadio"] label:hover { background:#ffffff18; }
    .block-container { padding:1.55rem 2rem 3rem; max-width:1600px; }
    h1,h2,h3 { font-family:Inter,Arial,sans-serif; letter-spacing:-.035em; color:var(--ink); }
    .eyebrow { font:600 10px Consolas,monospace; letter-spacing:.15em; color:var(--green); text-transform:uppercase; }
    .hero { border:1px solid #dce8df; background:linear-gradient(115deg,#fff 15%,#e9f4ed 100%); border-radius:20px; padding:23px 27px; margin:4px 0 20px; box-shadow:0 6px 22px #143a2d0b; }
    .hero h1 { margin:6px 0 4px; font-size:clamp(25px,3vw,34px); }
    .hero p { margin:0; color:#61766d; font-size:14px; }
    .kpi { border:1px solid var(--line); background:#fff; border-radius:16px; padding:16px 18px; min-height:106px; box-shadow:0 5px 18px #1a382b0a; }
    .kpi-label { font:600 10px Consolas,monospace; letter-spacing:.11em; color:#74857e; text-transform:uppercase; }
    .kpi-value { margin-top:9px; font:700 clamp(20px,2vw,29px) Inter,Arial,sans-serif; color:var(--ink); white-space:nowrap; letter-spacing:-.04em; }
    .kpi-note { margin-top:3px; color:#71817c; font-size:12px; line-height:1.35; }
    .section-label { font:600 10px Consolas,monospace; letter-spacing:.13em; color:var(--green); text-transform:uppercase; margin:7px 0 8px; }
    div[data-testid="stMetric"] { background:#fff; border:1px solid var(--line); border-radius:15px; padding:13px 16px; box-shadow:0 5px 18px #1a382b0a; }
    div[data-testid="stMetricLabel"] { color:#71817c; }
    div[data-testid="stDataFrame"] { border:1px solid var(--line); border-radius:12px; overflow:hidden; background:#fff; }
    div[data-testid="stVerticalBlockBorderWrapper"] { background:#fff; border-color:var(--line); border-radius:16px; box-shadow:0 5px 18px #1a382b08; }
    .mono { font-family:'DM Mono',monospace; }
    @media (max-width: 760px) {
      .block-container { padding:1rem .85rem 2rem; }
      .hero { padding:18px 17px; border-radius:15px; }
      .kpi { min-height:94px; padding:13px 14px; }
    }
    </style>
    """,
    unsafe_allow_html=True,
)


def read_output(name: str, required: bool = True) -> pd.DataFrame:
    path = config.OUT / name
    if not path.exists():
        if required:
            st.error(f"Missing `{name}`. Run the pipeline first to create outputs in `out/`.")
            st.stop()
        return pd.DataFrame()
    return pd.read_csv(path, dtype=str, keep_default_na=False)


def read_cache(schema: str, table: str) -> pd.DataFrame:
    try:
        return db.load(schema, table)
    except FileNotFoundError:
        return pd.DataFrame()


def bool_col(series: pd.Series) -> pd.Series:
    return series.astype(str).str.strip().str.lower().isin({"true", "1", "yes", "t"})


def selected_row_index(event, frame: pd.DataFrame):
    rows = getattr(getattr(event, "selection", None), "rows", [])
    if rows and 0 <= int(rows[0]) < len(frame):
        return int(rows[0])
    return None


def money(value) -> str:
    return f"${float(value):,.0f}"


def percent(value) -> str:
    return f"{float(value):.1%}"


@st.cache_data(ttl=120, show_spinner=False)
def load_evaluation_facts() -> tuple[dict, dict]:
    data_inputs = (
        "t3_intake.messages",
        "t3_intake.call_transcripts",
        "t4_bugs.slack_reports",
        "train_labels.t3_message_labels",
        "train_labels.t3_call_commitments",
        "train_labels.t4_report_labels",
    )
    debug_outputs = (
        "t3_asks_debug.csv",
        "t4_client_matches_debug.csv",
        "t4_issues_debug.csv",
    )
    if all((config.DATA / f"{name}.parquet").exists() for name in data_inputs) and all(
        (config.OUT / name).exists() for name in debug_outputs
    ):
        from eval.eval_t3_calls import evaluate as evaluate_calls
        from scripts.generate_brief import load_facts

        facts = load_facts()
        return facts, evaluate_calls("holdout")

    snapshot = load_dashboard_snapshot()
    if not snapshot:
        raise FileNotFoundError(
            "The local evaluation inputs are unavailable and "
            "`out/dashboard_snapshot.json` is missing. Run "
            "`python scripts/generate_dashboard_snapshot.py` before deploying."
        )
    facts = {
        "t3_accuracy": (snapshot["t3_accuracy"], snapshot["t3_review"]),
        "t4_accuracy": snapshot["t4_accuracy"],
        "review": snapshot["current_review_count"],
    }
    return facts, snapshot["calls"]


@st.cache_data(ttl=120, show_spinner=False)
def load_dashboard_snapshot() -> dict:
    path = config.OUT / "dashboard_snapshot.json"
    if not path.exists():
        return {}
    try:
        snapshot = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise ValueError(f"Invalid dashboard snapshot JSON at {path}: {error}") from error
    if not isinstance(snapshot, dict):
        raise ValueError(f"Expected a JSON object in {path}")
    return snapshot


@st.cache_data(ttl=30, show_spinner=False)
def load_usage_rows() -> list[dict]:
    path = config.LOGS / "llm_usage.jsonl"
    if not path.exists():
        return []
    rows = []
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError as error:
            raise ValueError(f"Invalid usage log JSON at {path}, line {line_number}: {error}") from error
        rows.append(row)
    return rows


def usage_rollup(rows: list[dict]) -> dict:
    by_model = {}
    total_input = 0
    total_output = 0
    total_cost = 0.0
    unpriced = set()
    missing_thoughts = 0
    by_tag = {}
    by_run = {}
    for row in rows:
        model = str(row.get("model", "unknown"))
        input_tokens = int(row.get("input_tokens", 0))
        output_tokens = int(row.get("output_tokens", 0))
        total_input += input_tokens
        total_output += output_tokens
        if model.startswith("gemini") and "thinking_tokens" not in row:
            missing_thoughts += 1
        model_totals = by_model.setdefault(model, {"calls": 0, "input": 0, "output": 0, "cost": 0.0})
        model_totals["calls"] += 1
        model_totals["input"] += input_tokens
        model_totals["output"] += output_tokens
        if model in config.PRICES:
            input_rate, output_rate = config.PRICES[model]
            row_cost = (input_tokens * input_rate + output_tokens * output_rate) / 1_000_000
            model_totals["cost"] += row_cost
            total_cost += row_cost
        else:
            unpriced.add(model)
        tag = str(row.get("tag", "unknown") or "unknown")
        tag_totals = by_tag.setdefault(tag, {"calls": 0, "input": 0, "output": 0})
        tag_totals["calls"] += 1
        tag_totals["input"] += input_tokens
        tag_totals["output"] += output_tokens
        run_id = str(row.get("run_id", "") or "")
        if run_id:
            run = by_run.setdefault(run_id, {"calls": 0, "input": 0, "output": 0, "cost": 0.0, "latest": ""})
            run["calls"] += 1
            run["input"] += input_tokens
            run["output"] += output_tokens
            run["cost"] += row_cost if model in config.PRICES else 0.0
            run["latest"] = max(run["latest"], str(row.get("ts", "")))
    latest_run_id = max(by_run, key=lambda run_id: by_run[run_id]["latest"], default="")
    return {
        "calls": len(rows),
        "input": total_input,
        "output": total_output,
        "cost": total_cost,
        "by_model": by_model,
        "by_tag": by_tag,
        "by_run": by_run,
        "latest_run_id": latest_run_id,
        "unscoped_calls": sum(not str(row.get("run_id", "") or "") for row in rows),
        "unpriced": sorted(unpriced),
        "missing_thoughts": missing_thoughts,
    }


def show_hero(kicker: str, title: str, subtitle: str) -> None:
    st.markdown(
        f'<div class="hero"><div class="eyebrow">{kicker}</div>'
        f"<h1>{title}</h1><p>{subtitle}</p></div>",
        unsafe_allow_html=True,
    )


def kpi(label: str, value: str, note: str = "") -> None:
    st.markdown(
        f'<div class="kpi"><div class="kpi-label">{label}</div>'
        f'<div class="kpi-value">{value}</div><div class="kpi-note">{note}</div></div>',
        unsafe_allow_html=True,
    )


def download_button(label: str, frame: pd.DataFrame, filename: str) -> None:
    st.download_button(
        label,
        frame.to_csv(index=False).encode("utf-8"),
        file_name=filename,
        mime="text/csv",
    )


ASK_PLAYBOOK = {
    "report_request": "Confirm the report format and period, verify scope, assign an owner, and set a delivery date.",
    "delivery_request": "Verify this is an agreed deliverable, check for an existing task, then assign an owner and send it.",
    "performance_question": "Review the relevant analytics period and metrics; respond with evidence and explain any material change.",
    "approval_given": "Record the approval against the draft or task and let the delivery owner proceed.",
    "status_question": "Find the linked task, confirm its current owner/state, and reply with a realistic next update.",
    "broken_link_bug": "Reproduce the URL, capture the failing page and redirect, then link or create an engineering bug.",
    "content_quality_complaint": "Review the cited example against the brief, agree the correction, and add a QA check before resending.",
    "new_work_request": "Compare the request to the SOW; if out of scope, estimate effort and get written approval before starting.",
    "scheduling": "Confirm a time and timezone, then send the calendar invite.",
    "access_tracking": "Confirm the affected property and access level; verify credentials/tracking with a test event.",
    "billing": "Reconcile the invoice or payment against the contract and reply with the supporting detail.",
    "cancel_pause": "Escalate to the account lead promptly; confirm requested pause/cancel dates and any transition obligations.",
    "fyi_thanks": "No operational task unless the message contains a separate request.",
    "client_instruction": "Record this as a standing preference and share it with the relevant delivery owners.",
    "content_change_request": "Identify the existing asset and requested edit, confirm scope/deadline, then update and QA the revision.",
    "task_relevance_complaint": "Clarify the intended outcome with the client, then re-scope or stop the misaligned work.",
    "renewal_commercial": "Route to the account/commercial owner; confirm dates, options and written approval before scope changes.",
    "service_complaint": "Acknowledge the service concern, identify an accountable owner, and agree a concrete follow-up time.",
}
ISSUE_PLAYBOOK = {
    "bug": "Reproduce with one affected client/report, capture environment and steps, fix the root cause, then add a regression test.",
    "feature_request": "Keep separate from defects; quantify client demand and MRR, assess product scope, then prioritize with Product.",
    "quality_miss": "Compare representative bad outputs with the expected brief, correct the source/prompt or QA gate, and sample-check after the change.",
    "training_gap": "Document the correct workflow, update onboarding/help content, and verify users can complete the task.",
    "ops_alert": "Check current capacity, quota/credit usage and rate limits; mitigate with monitoring, throttling or approved capacity changes.",
}


def issue_drilldown(issue_id: str) -> None:
    match = issues[issues["issue_id"] == issue_id]
    if match.empty:
        return
    issue = match.iloc[0]
    st.markdown(f"### {issue['issue_title']}")
    st.caption(f"{issue['issue_id']} · {issue['issue_type']} · {issue['report_count']} reports")
    metric_cols = st.columns(3)
    with metric_cols[0]: st.metric("Affected clients", issue["clients_affected"])
    with metric_cols[1]: st.metric("MRR exposure", money(issue["mrr_affected"]))
    with metric_cols[2]: st.metric("Possible regression", "Yes" if issue["regression_bool"] else "No")
    fix_id = str(issue.get("fix_id", "") or "")
    if fix_id.lower() not in {"", "nan", "none"}:
        st.caption(f"Related shipped fix: {fix_id}")
    if issue.get("reason", ""):
        st.markdown("**Problem summary**")
        st.write(issue["reason"])
    approach = ISSUE_PLAYBOOK.get(issue["issue_type"], "Review the evidence and assign an owner to determine the next step.")
    if issue["regression_bool"]:
        approach = (
            f"Possible regression after {issue.get('fix_id') or 'a shipped fix'}: "
            "reproduce on a report posted after the fix, compare pre/post behavior, and add a regression test. "
            + approach
        )
    st.markdown("**Recommended response**")
    st.info(approach)
    if issue.get("client_names", ""):
        st.caption(f"Clients: {issue['client_names']}")
    linked = reports[reports["issue_id"] == issue_id]
    if not linked.empty:
        with st.expander(f"Inspect its {len(linked)} source reports", expanded=False):
            report_cols = [c for c in ["report_id", "channel", "posted_at", "text"] if c in linked]
            if linked["text"].fillna("").ne("").any():
                st.dataframe(linked[report_cols], width="stretch", hide_index=True)
            else:
                st.info("Raw report text is not included in this public deployment.")


def ask_drilldown(ask) -> None:
    def value(name, default=""):
        result = ask.get(name, default)
        return default if pd.isna(result) else result

    client = value("client", "Client") or "Client"
    ask_type = value("ask_type", "needs review")
    msg_id = value("msg_id", "unknown")
    ask_no = value("ask_no", "unknown")
    channel = value("channel") or "channel not recorded"
    text = value("text") or "Original message text is not included in this deployment."
    summary = value("summary")
    reason = value("reason")
    in_sow = value("in_sow")
    due_date = value("due_date")
    urgent = value("urgent", False)
    duplicate = value("duplicate_of_task")

    st.markdown(f"### {client} · {ask_type}")
    st.caption(f"Message {msg_id} · ask {ask_no} · {channel}")
    st.markdown("**Client message**")
    st.write(text)
    st.markdown("**What the system understood**")
    st.write(summary or reason or "No additional interpretation is available.")
    if reason and summary:
        st.caption(f"Classification rationale: {reason}")
    details = st.columns(4)
    with details[0]: st.metric("SOW", in_sow or "Review")
    with details[1]: st.metric("Due date", due_date or "Not specified")
    with details[2]: st.metric("Urgent", "Yes" if bool_col(pd.Series([urgent])).iloc[0] else "No")
    with details[3]: st.metric("Existing task", duplicate or "Not detected")
    st.markdown("**Recommended handling**")
    guidance = ASK_PLAYBOOK.get(ask_type, "Confirm the client's intended outcome and route to an accountable owner.")
    if in_sow == "out":
        guidance += " This request is marked out of SOW: obtain approval/estimate before committing delivery."
    elif in_sow == "":
        guidance += " SOW match is unresolved: verify scope before promising delivery."
    if duplicate:
        guidance += f" Update or link existing task {duplicate} instead of opening a duplicate."
    st.info(guidance)
    if bool_col(pd.Series([value("needs_review", False)])).iloc[0]:
        st.warning(f"Needs human review: {value('flags') or reason or 'Review the source message.'}")
    elif not asks_debug_available:
        st.caption("Per-ask review flags are not included in this public deployment.")


def commitment_drilldown(commitment, commitment_debug: pd.DataFrame) -> None:
    st.markdown(f"### {commitment.commitment}")
    st.caption(f"Call {commitment.call_id} · action owner: {commitment.owner_side or 'needs review'}")
    st.markdown("**Commitment**")
    st.write(f"{commitment.owner_side.title() if commitment.owner_side else 'Unclear'} to complete: {commitment.commitment}")
    st.metric("Due date", commitment.due_date or "Not specified")
    matched = pd.DataFrame()
    if {"call_id", "commitment_no"}.issubset(commitment_debug.columns):
        matched = commitment_debug[
            (commitment_debug["call_id"] == commitment.call_id)
            & (commitment_debug["commitment_no"] == commitment.commitment_no)
        ]
    if not matched.empty:
        evidence = matched.iloc[0].get("evidence_quote", "")
        if evidence:
            st.markdown("**Transcript evidence**")
            st.text(evidence)
        flags = matched.iloc[0].get("flags", "")
        if flags:
            st.warning(f"Needs human review: {flags}")
    else:
        st.caption("Transcript evidence is not included in this deployment.")
    st.markdown("**Recommended handling**")
    st.info(
        "Create or update the action in the delivery tracker, assign the named owner, "
        "calendar the due date if present, and confirm completion with the other party."
    )


asks = read_output("t3_asks.csv")
asks_debug_available = (config.OUT / "t3_asks_debug.csv").exists()
asks_debug = read_output("t3_asks_debug.csv", required=False)
if not asks_debug_available:
    asks_debug = pd.DataFrame({
        "msg_id": asks["msg_id"],
        "ask_no": asks["ask_no"],
        "needs_review": False,
        "flags": "",
        "confidence": "",
        "summary": "",
        "urgent": asks["urgent"],
        "reason": asks["reason"],
    })
commitments = read_output("t3_commitments.csv")
commitments_debug = read_output("t3_commitments_debug.csv", required=False)
issues = read_output("t4_issues.csv")
reports = read_output("t4_reports.csv")
issues_debug = read_output("t4_issues_debug.csv", required=False)
client_matches_debug = read_output("t4_client_matches_debug.csv", required=False)

messages = read_cache("t3_intake", "messages")
t3_clients = read_cache("t3_intake", "clients")
bug_reports = read_cache("t4_bugs", "slack_reports")
t4_clients = read_cache("t4_bugs", "clients")

asks["urgent_bool"] = bool_col(asks["urgent"])
asks_debug["review_bool"] = bool_col(asks_debug["needs_review"])
current_review_count = (
    int(asks_debug["review_bool"].sum())
    if asks_debug_available
    else int(load_dashboard_snapshot()["current_review_count"])
)
issues["regression_bool"] = bool_col(issues["possible_regression"])
issues["report_count_num"] = pd.to_numeric(issues["report_count"], errors="coerce").fillna(0)
issues["clients_num"] = pd.to_numeric(issues["clients_affected"], errors="coerce").fillna(0)
issues["mrr_num"] = pd.to_numeric(issues["mrr_affected"], errors="coerce").fillna(0)

if not messages.empty:
    asks = asks.merge(messages[["msg_id", "client_id", "sent_at", "channel", "text"]],
                      on="msg_id", how="left")
    if "client_id" not in asks_debug.columns:
        asks_debug = asks_debug.merge(messages[["msg_id", "client_id"]], on="msg_id", how="left")
    asks_debug = asks_debug.merge(messages[["msg_id", "sent_at", "channel", "text"]],
                                  on="msg_id", how="left")
    asks = asks.merge(
        asks_debug[["msg_id", "ask_no", "needs_review", "flags", "confidence", "summary"]],
        on=["msg_id", "ask_no"], how="left",
    )
    if not t3_clients.empty:
        client_names = dict(zip(t3_clients["client_id"], t3_clients["client_name"]))
        asks["client"] = asks["client_id"].map(client_names).fillna(asks["client_id"])
        asks_debug["client"] = asks_debug["client_id"].map(client_names).fillna(asks_debug["client_id"])
else:
    asks["client"] = ""
    asks_debug["client"] = ""
    asks["sent_at"] = ""
    asks["channel"] = ""
    asks["text"] = ""
    asks_debug["sent_at"] = ""
    asks_debug["channel"] = ""
    asks_debug["text"] = ""

if not bug_reports.empty:
    reports = reports.merge(
        bug_reports[["report_id", "channel", "posted_at", "author", "text"]],
        on="report_id", how="left",
    )
else:
    reports["channel"] = ""
    reports["posted_at"] = ""
    reports["author"] = ""
    reports["text"] = ""
if not client_matches_debug.empty:
    reports = reports.merge(
        client_matches_debug[["report_id", "client_ids", "flags"]].rename(
            columns={"flags": "client_match_flags"}
        ),
        on="report_id", how="left",
    )
    if not t4_clients.empty:
        client_names = dict(zip(t4_clients["client_id"].astype(str), t4_clients["client_name"]))
        reports["client_attribution"] = reports["client_ids"].fillna("").map(
            lambda value: ", ".join(
                client_names.get(cid, cid) for cid in value.split(";") if cid
            ) or "No safe client match"
        )
    else:
        reports["client_attribution"] = reports["client_ids"].fillna("").map(
            lambda value: value or "No safe client match"
        )
else:
    reports["client_attribution"] = "Attribution data unavailable"
if not issues_debug.empty:
    issues = issues.merge(issues_debug[["issue_id", "clients", "late_reports", "flags", "reason"]],
                          on="issue_id", how="left")
    if not t4_clients.empty:
        client_names = dict(zip(t4_clients["client_id"].astype(str), t4_clients["client_name"]))
        issues["client_names"] = issues["clients"].fillna("").map(
            lambda value: ", ".join(client_names.get(cid, cid) for cid in value.split(";") if cid)
        )

st.sidebar.markdown('<div class="eyebrow">PASSIONFRUIT / OPS</div>', unsafe_allow_html=True)
st.sidebar.title("Ops Radar")
st.sidebar.caption("Client intake + product signal")
page = st.sidebar.radio(
    "Workspace",
    ["Overview", "Client asks", "Bug triage", "Call commitments", "Quality & cost"],
    label_visibility="collapsed",
)
st.sidebar.divider()
st.sidebar.caption("Read-only analysis · generated from latest CSV outputs")
st.sidebar.caption("Use the filters and issue selectors to explore. Downloads export the current view.")
if st.sidebar.button("Refresh dashboard data", width="stretch"):
    st.cache_data.clear()
    st.rerun()
st.sidebar.caption("Refresh after rerunning the pipeline to update scorecards and usage logs.")

if page == "Overview":
    show_hero("OPERATIONS SNAPSHOT · 01", "Turn noise into next steps.",
              "An operations snapshot of client asks, delivery commitments, and recurring tool issues.")
    review_count = current_review_count
    urgent_count = int(asks["urgent_bool"].sum())
    regression_count = int(issues["regression_bool"].sum())
    mrr_total = issues["mrr_num"].max() if not issues.empty else 0
    cols = st.columns(4)
    with cols[0]: kpi("Client asks", f"{len(asks):,}", f"Across {asks['msg_id'].nunique():,} messages")
    with cols[1]: kpi("Needs review", f"{review_count:,}", "Uncertain extraction or rule match")
    with cols[2]: kpi("Urgent asks", f"{urgent_count:,}", "Priority signals from client messages")
    with cols[3]: kpi("Top issue exposure", money(mrr_total), "MRR on highest-impact issue")

    left, right = st.columns([1.2, 1])
    with left:
        with st.container(border=True):
            st.markdown('<div class="section-label">Issue impact · ranked by MRR</div>', unsafe_allow_html=True)
            chart = issues.sort_values(["mrr_num", "report_count_num"], ascending=False).head(8)
            st.bar_chart(chart.set_index("issue_title")["mrr_num"], color="#16836b", horizontal=True)
    with right:
        with st.container(border=True):
            st.markdown('<div class="section-label">Incoming ask mix</div>', unsafe_allow_html=True)
            ask_mix = asks["ask_type"].replace("", "Needs review").value_counts().head(9)
            st.bar_chart(ask_mix, color="#d99939", horizontal=True)
    if not issues.empty:
        issue_options = {
            f"{row.issue_id} · {row.issue_title}": row.issue_id
            for row in issues.sort_values(["mrr_num", "report_count_num"], ascending=False).itertuples()
        }
        selected_issue = st.selectbox("Explore a ranked issue", list(issue_options), key="overview_issue")
        with st.container(border=True):
            issue_drilldown(issue_options[selected_issue])
    st.markdown('<div class="section-label">Items to look at</div>', unsafe_allow_html=True)
    if asks_debug_available:
        urgent_review = asks_debug[asks_debug["review_bool"] | bool_col(asks_debug["urgent"])]
    else:
        urgent_review = asks[asks["urgent_bool"]]
    if not urgent_review.empty:
        cols = [c for c in ["msg_id", "client", "ask_type", "urgent", "reason"] if c in urgent_review]
        st.dataframe(urgent_review[cols].head(8), width="stretch", hide_index=True)
    else:
        st.success("No urgent or review-flagged asks.")
    regressions = issues[issues["regression_bool"]]
    if not regressions.empty:
        st.warning(f"{len(regressions)} issue(s) may have regressed after a shipped fix.")
        st.dataframe(regressions[[c for c in ["issue_id", "issue_title", "fix_id", "late_reports"] if c in regressions]],
                     width="stretch", hide_index=True)
    with st.container(border=True):
        st.markdown('<div class="section-label">Visible practice-label snapshot</div>', unsafe_allow_html=True)
        facts, call_facts = load_evaluation_facts()
        t3_scores, _ = facts["t3_accuracy"]
        t3_mean = sum(t3_scores.values()) / len(t3_scores) if t3_scores else 0
        score_cols = st.columns(3)
        with score_cols[0]:
            kpi("Task 3 · mean field accuracy", percent(t3_mean), "5 fields · 54 labelled asks")
        with score_cols[1]:
            kpi("Task 4 · pairwise F1", percent(facts["t4_accuracy"]["f1"]), "29 labelled reports")
        with score_cols[2]:
            kpi(
                "Calls · owner / deadline",
                f"{percent(call_facts['owner_side'])} / {percent(call_facts['due_date'])}",
                "5 labelled commitments",
            )
        st.caption("Development evidence only: the visible sample is small and was used during iteration. These metrics are not a hidden-set or official take-home score.")

elif page == "Client asks":
    show_hero("TASK 3 · INTAKE", "Client asks", "Find commitments hidden in messages and focus on work that needs action.")
    c1, c2, c3, c4 = st.columns(4)
    with c1: kpi("Total asks", f"{len(asks):,}")
    with c2: kpi("Urgent", f"{int(asks['urgent_bool'].sum()):,}")
    with c3: kpi("Needs review", f"{current_review_count:,}")
    with c4: kpi("Possible duplicates", f"{int(asks['duplicate_of_task'].ne('').sum()):,}")

    filters = st.columns(4)
    with filters[0]:
        types = sorted(v for v in asks["ask_type"].dropna().unique() if v)
        selected_types = st.multiselect("Ask type", types)
    with filters[1]:
        clients = sorted(v for v in asks["client"].dropna().unique() if v)
        selected_clients = st.multiselect("Client", clients)
    with filters[2]:
        sow_options = sorted(v for v in asks["in_sow"].dropna().unique() if v)
        selected_sow = st.multiselect("Scope", sow_options)
    with filters[3]:
        urgency = st.selectbox("Priority", ["All", "Urgent only", "Not urgent"])
    search_col, review_col = st.columns([2, 1])
    with search_col:
        ask_search = st.text_input("Search message text", placeholder="Try a client name, phrase, or deliverable")
    with review_col:
        review_only = st.checkbox(
            "Needs review only",
            disabled=not asks_debug_available,
            help="Per-ask review details are not part of the public output bundle."
            if not asks_debug_available else None,
        )

    filtered = asks.copy()
    if selected_types: filtered = filtered[filtered["ask_type"].isin(selected_types)]
    if selected_clients: filtered = filtered[filtered["client"].isin(selected_clients)]
    if selected_sow: filtered = filtered[filtered["in_sow"].isin(selected_sow)]
    if urgency == "Urgent only": filtered = filtered[filtered["urgent_bool"]]
    elif urgency == "Not urgent": filtered = filtered[~filtered["urgent_bool"]]
    if ask_search:
        filtered = filtered[filtered["text"].str.contains(ask_search, case=False, na=False)]
    if review_only:
        flagged_ids = set(asks_debug.loc[asks_debug["review_bool"], "msg_id"])
        filtered = filtered[filtered["msg_id"].isin(flagged_ids)]
    start, end = st.columns(2)
    if "sent_at" in filtered and filtered["sent_at"].ne("").any():
        dates = pd.to_datetime(filtered["sent_at"], errors="coerce").dropna()
        if not dates.empty:
            with start: after = st.date_input("From", dates.min().date())
            with end: before = st.date_input("To", dates.max().date())
            date_series = pd.to_datetime(filtered["sent_at"], errors="coerce").dt.date
            filtered = filtered[(date_series >= after) & (date_series <= before)]

    st.caption(f"Showing {len(filtered):,} of {len(asks):,} asks")
    display_cols = [c for c in ["msg_id", "client", "ask_no", "ask_type", "in_sow",
                                "due_date", "duplicate_of_task", "urgent", "text", "reason"]
                    if c in filtered]
    st.caption("Select the checkbox at the far left of a row to open its task dossier below. Use the filters to narrow the list first.")
    filtered = filtered.reset_index(drop=True)
    ask_event = st.dataframe(
        filtered[display_cols], width="stretch", hide_index=True, height=520,
        key="asks_grid", on_select="rerun", selection_mode="single-row",
        column_config={"text": st.column_config.TextColumn("Message", width="large"),
                       "reason": st.column_config.TextColumn("Reason", width="large")},
    )
    download_button("Download filtered asks CSV", filtered[display_cols], "client_asks_filtered.csv")
    selected_ask_index = selected_row_index(ask_event, filtered)
    if selected_ask_index is not None:
        with st.container(border=True):
            ask_drilldown(filtered.iloc[selected_ask_index])
    else:
        st.info("Select a message using the checkbox at the far left to see its evidence, interpretation, and recommended next step.")
    st.markdown('<div class="section-label">Review queue</div>', unsafe_allow_html=True)
    review = asks_debug[asks_debug["review_bool"]]
    if not asks_debug_available:
        st.info(
            f"{current_review_count} asks were flagged in the published evaluation snapshot, "
            "but row-level review details are not included in this public deployment."
        )
    elif not review.empty:
        review_cols = [c for c in ["msg_id", "client", "ask_type", "summary", "flags",
                                   "confidence", "reason"] if c in review]
        st.dataframe(review[review_cols], width="stretch", hide_index=True)
    else:
        st.success("Nothing is currently flagged for review.")

elif page == "Bug triage":
    show_hero("TASK 4 · PRODUCT SIGNAL", "Bug triage", "Group noisy reports into ranked issues, with client exposure and regression signals.")
    if not client_matches_debug.empty:
        unattributed = reports.loc[
            reports["client_ids"].fillna("").eq(""), "report_id"
        ].nunique()
        if unattributed:
            st.warning(
                f"{unattributed} of {reports['report_id'].nunique()} reports have no safe "
                "client attribution. Their MRR is excluded; inspect them in the report explorer."
            )
    else:
        st.caption(
            "Per-report attribution evidence is not included in this deployment; "
            "issue-level client counts and MRR remain precomputed."
        )
    regressions = issues[issues["regression_bool"]]
    cols = st.columns(4)
    with cols[0]: kpi("Real issues", f"{len(issues):,}")
    with cols[1]: kpi("Reports", f"{reports['report_id'].nunique():,}")
    with cols[2]: kpi("Possible regressions", f"{len(regressions):,}")
    with cols[3]: kpi("Highest issue MRR", money(issues["mrr_num"].max() if len(issues) else 0))
    f1, f2, f3 = st.columns(3)
    with f1:
        selected_types = st.multiselect("Issue type", sorted(issues["issue_type"].unique()))
    with f2:
        selected_fixes = st.selectbox("Shipped fix", ["All", "Matched", "No fix"])
    with f3:
        regression_filter = st.selectbox("Regression", ["All", "Possible regression", "No regression"])
    filtered = issues.copy()
    if selected_types: filtered = filtered[filtered["issue_type"].isin(selected_types)]
    if selected_fixes == "Matched": filtered = filtered[filtered["fix_id"].ne("")]
    elif selected_fixes == "No fix": filtered = filtered[filtered["fix_id"].eq("")]
    if regression_filter == "Possible regression": filtered = filtered[filtered["regression_bool"]]
    elif regression_filter == "No regression": filtered = filtered[~filtered["regression_bool"]]
    cols = [c for c in ["issue_id", "issue_title", "issue_type", "report_count",
                        "clients_affected", "mrr_affected", "client_names", "fix_id",
                        "possible_regression"] if c in filtered]
    st.caption("Select the checkbox at the far left of an issue to open its evidence, client impact, and recommended response.")
    filtered = filtered.reset_index(drop=True)
    issue_event = st.dataframe(
        filtered[cols], width="stretch", hide_index=True, height=440,
        key="issues_grid", on_select="rerun", selection_mode="single-row",
    )
    download_button("Download filtered issues CSV", filtered[cols], "issues_filtered.csv")
    selected_issue_index = selected_row_index(issue_event, filtered)
    if selected_issue_index is not None:
        with st.container(border=True):
            issue_drilldown(filtered.iloc[selected_issue_index]["issue_id"])

    st.markdown('<div class="section-label">Report explorer</div>', unsafe_allow_html=True)
    if not reports.empty:
        report_filters = st.columns(4)
        with report_filters[0]:
            issue_titles = ["All"] + sorted(reports["issue_title"].dropna().unique().tolist())
            report_issue = st.selectbox("Issue", issue_titles)
        with report_filters[1]:
            channels = ["All"] + sorted(reports["channel"].dropna().unique().tolist())
            report_channel = st.selectbox("Channel", channels)
        with report_filters[2]:
            search = st.text_input("Search report text")
        with report_filters[3]:
            attribution_filter = st.selectbox(
                "Client attribution",
                ["All", "Safe match", "No safe match"]
                if not client_matches_debug.empty else ["All"],
            )
        report_view = reports.copy()
        if report_issue != "All": report_view = report_view[report_view["issue_title"] == report_issue]
        if report_channel != "All": report_view = report_view[report_view["channel"] == report_channel]
        if search: report_view = report_view[report_view["text"].str.contains(search, case=False, na=False)]
        if attribution_filter == "Safe match":
            report_view = report_view[report_view["client_ids"].fillna("").ne("")]
        elif attribution_filter == "No safe match":
            report_view = report_view[report_view["client_ids"].fillna("").eq("")]
        report_cols = [c for c in ["report_id", "issue_id", "issue_title", "issue_type",
                                   "channel", "posted_at", "client_attribution",
                                   "client_match_flags", "text"] if c in report_view]
        st.caption("Select the checkbox at the far left of a report to see its raw text, grouped issue, and why that issue matters.")
        report_view = report_view.reset_index(drop=True)
        report_event = st.dataframe(
            report_view[report_cols], width="stretch", hide_index=True, height=360,
            key="reports_grid", on_select="rerun", selection_mode="single-row",
        )
        download_button("Download filtered reports CSV", report_view[report_cols], "reports_filtered.csv")
        selected_report_index = selected_row_index(report_event, report_view)
        if selected_report_index is not None:
            report = report_view.iloc[selected_report_index]
            linked_issue = issues[issues["issue_id"] == report["issue_id"]]
            with st.container(border=True):
                st.markdown(f"### Report {report['report_id']} · {report['issue_title']}")
                st.caption(f"{report['channel']} · {report['posted_at']} · {report['issue_type']}")
                if not client_matches_debug.empty:
                    st.markdown("**Client attribution**")
                    client_ids = str(report.get("client_ids", "")).strip()
                    if client_ids:
                        st.write(report.get("client_attribution", "Matched"))
                    else:
                        st.warning(
                            "No client name was present or safely matched. This report's "
                            "revenue impact is not credited; do not infer a client."
                        )
                    match_flags = str(report.get("client_match_flags", "")).strip()
                    if match_flags:
                        st.caption(f"Match notes: {match_flags}")
                else:
                    st.caption("Per-report client attribution details are not included in this deployment.")
                st.markdown("**Original report**")
                st.write(report["text"] or "Raw report text is not included in this public deployment.")
                if not linked_issue.empty:
                    info = linked_issue.iloc[0]
                    st.markdown("**Issue context and recommended response**")
                    st.write(info.get("reason", "Issue group has no additional summary."))
                    st.info(ISSUE_PLAYBOOK.get(
                        info["issue_type"], "Review the evidence and assign an accountable owner."
                    ))

elif page == "Call commitments":
    show_hero("TASK 3 · CALLS", "Promises made on calls", "Track the next action by owner and due date.")
    agency = int((commitments["owner_side"] == "agency").sum())
    client = int((commitments["owner_side"] == "client").sum())
    cols = st.columns(3)
    with cols[0]: kpi("Commitments", f"{len(commitments):,}")
    with cols[1]: kpi("Agency-owned", f"{agency:,}")
    with cols[2]: kpi("Client-owned", f"{client:,}")
    owner_filter = st.selectbox("Owner", ["All", "agency", "client"])
    commitment_view = commitments.copy()
    if owner_filter != "All": commitment_view = commitment_view[commitment_view["owner_side"] == owner_filter]
    if "due_date" in commitment_view:
        commitment_view["_sort_date"] = pd.to_datetime(commitment_view["due_date"], errors="coerce")
        commitment_view = commitment_view.sort_values("_sort_date", na_position="last").drop(columns="_sort_date")
    st.caption("Select the checkbox at the far left of a commitment to open its transcript evidence and follow-up guidance.")
    commitment_view = commitment_view.reset_index(drop=True)
    commitment_event = st.dataframe(
        commitment_view, width="stretch", hide_index=True,
        key="commitments_grid", on_select="rerun", selection_mode="single-row",
    )
    download_button("Download commitments CSV", commitment_view, "commitments_filtered.csv")
    selected_commitment_index = selected_row_index(commitment_event, commitment_view)
    if selected_commitment_index is not None:
        with st.container(border=True):
            commitment_drilldown(
                commitment_view.iloc[selected_commitment_index],
                commitments_debug,
            )

elif page == "Quality & cost":
    show_hero(
        "QUALITY · COST · TRUST",
        "Evidence before claims.",
        "A transparent view of labelled-sample performance, token usage, review risk, and data-policy limits.",
    )
    facts, call_facts = load_evaluation_facts()
    t3_scores, holdout_review = facts["t3_accuracy"]
    t4_scores = facts["t4_accuracy"]
    t3_mean = sum(t3_scores.values()) / len(t3_scores) if t3_scores else 0

    st.warning(
        f"There is no official single take-home percentage. The {percent(t3_mean)} Task 3 "
        f"figure below is the macro-average of five field accuracies on "
        f"{holdout_review['aligned']} visible labelled asks; it is not overall project "
        "accuracy or hidden-set performance."
    )
    snapshot_generated = load_dashboard_snapshot().get("generated_at")
    if snapshot_generated:
        st.caption(f"Hosted aggregate snapshot refreshed: {snapshot_generated}")
    score_cols = st.columns(4)
    with score_cols[0]:
        kpi("Task 3 · mean field accuracy", percent(t3_mean), "5 fields · n=54 asks")
    with score_cols[1]:
        kpi("Task 4 · grouping F1", percent(t4_scores["f1"]), f"n={t4_scores['reports']} labelled reports")
    with score_cols[2]:
        kpi("Calls · owner accuracy", percent(call_facts["owner_side"]), f"n={call_facts['labelled']} commitments")
    with score_cols[3]:
        kpi("Calls · deadline accuracy", percent(call_facts["due_date"]), "Wording needs human review")

    quality_left, quality_right = st.columns(2)
    with quality_left:
        with st.container(border=True):
            st.markdown('<div class="section-label">Task 3 · exact accuracy by field</div>', unsafe_allow_html=True)
            field_scores = pd.Series(
                {name.replace("_", " ").title(): value for name, value in t3_scores.items()},
                name="Accuracy",
            )
            st.bar_chart(field_scores, horizontal=True, x_label="Exact accuracy", y_label="Output field",
                         color="#16836b")
            st.caption("Every field is measured separately; the mean above weights the five fields equally.")
    with quality_right:
        with st.container(border=True):
            st.markdown('<div class="section-label">Task 4 · report grouping</div>', unsafe_allow_html=True)
            grouping_scores = pd.Series(
                {name.title(): t4_scores[name] for name in ("precision", "recall", "f1")},
                name="Score",
            )
            st.bar_chart(grouping_scores, horizontal=True, x_label="Score", y_label="Pairwise metric",
                         color="#d99939")
            st.caption(
                f"{t4_scores['tp']} same-issue pairs correct; {t4_scores['fp']} false merges; "
                f"{t4_scores['fn']} missed pairs out of {t4_scores['pairs']} labelled report pairs. "
                "Small sample; perfect observed score is not a generalization guarantee."
            )

    review_cols = st.columns(3)
    with review_cols[0]:
        kpi("Current review queue", f"{current_review_count:,}",
            f"of {len(asks):,} generated asks")
    with review_cols[1]:
        kpi("Flagged error rate", percent(holdout_review["flagged_error"]),
            f"{holdout_review['flagged']} flagged labelled asks")
    with review_cols[2]:
        kpi("Unflagged error rate", percent(holdout_review["unflagged_error"]),
            f"Flags caught {holdout_review['flagged_caught']} / {holdout_review['all_errors']} asks with errors")
    st.caption("Review flags are a routing heuristic, not calibrated confidence. Call commitment wording is assessed by a person, not exact-string scoring.")

    st.markdown('<div class="section-label">Recorded model usage</div>', unsafe_allow_html=True)
    usage_rows = load_usage_rows()
    snapshot_usage = load_dashboard_snapshot().get("usage", {})
    usage = usage_rollup(usage_rows) if usage_rows else snapshot_usage
    usage_available = bool(usage_rows) or bool(snapshot_usage)
    usage_source = "local usage log" if usage_rows else "published aggregate snapshot"
    if usage_available:
        st.caption(f"Usage source: {usage_source}. This is historical provider usage, not live traffic.")
    else:
        usage = usage_rollup([])
    usage_cols = st.columns(4)
    with usage_cols[0]:
        kpi("Logged successful calls", f"{usage['calls']:,}", "Failed attempts are not logged")
    with usage_cols[1]:
        kpi("Input tokens", f"{usage['input']:,}", "Across usage-log history")
    with usage_cols[2]:
        kpi("Output tokens", f"{usage['output']:,}", "May omit historical thought tokens")
    with usage_cols[3]:
        estimate_label = "Unavailable" if usage["unpriced"] else f"${usage['cost']:.4f}"
        kpi("Configured-rate estimate", estimate_label, "Not a provider invoice")

    if not usage_available:
        st.info("No model usage log or aggregate snapshot is available.")
    else:
        usage_left, usage_right = st.columns(2)
        with usage_left:
            with st.container(border=True):
                st.markdown('<div class="section-label">Requests by workflow</div>', unsafe_allow_html=True)
                workflow = pd.DataFrame.from_dict(usage["by_tag"], orient="index").sort_values("calls")
                if not workflow.empty:
                    st.bar_chart(workflow[["calls"]], horizontal=True, color="#16836b")
                else:
                    st.info("No tagged API usage rows.")
        with usage_right:
            with st.container(border=True):
                st.markdown('<div class="section-label">Usage by model</div>', unsafe_allow_html=True)
                model_usage = pd.DataFrame.from_dict(usage["by_model"], orient="index")
                if not model_usage.empty:
                    model_usage.index.name = "Model"
                    st.dataframe(
                        model_usage.reset_index().rename(columns={
                            "calls": "Successful calls",
                            "input": "Input tokens",
                            "output": "Output tokens",
                            "cost": "Estimated USD",
                        }),
                        width="stretch",
                        hide_index=True,
                    )
                else:
                    st.info("No model usage records.")

        if usage["latest_run_id"]:
            run_id = usage["latest_run_id"]
            run = usage["by_run"][run_id]
            st.info(
                f"Latest logged run ID `{run_id}`: {run['calls']} successful calls, "
                f"{run['input']:,} input and {run['output']:,} output tokens; "
                f"configured-rate estimate ${run['cost']:.4f}. Confirm all pipeline stages "
                "used this same ID before calling it a full-run cost."
            )
        if usage["unscoped_calls"]:
            gemini_models = [
                model for model in usage["by_model"] if model.startswith("gemini")
            ]
            gemini_calls = sum(usage["by_model"][model]["calls"] for model in gemini_models)
            gemini_input = sum(usage["by_model"][model]["input"] for model in gemini_models)
            gemini_output = sum(usage["by_model"][model]["output"] for model in gemini_models)
            gemini_cost = sum(usage["by_model"][model]["cost"] for model in gemini_models)
            legacy_models = [
                model for model in usage["by_model"] if not model.startswith("gemini")
            ]
            legacy_calls = sum(usage["by_model"][model]["calls"] for model in legacy_models)
            legacy_note = (
                f" There are also {legacy_calls} calls to older model(s): "
                f"{', '.join(legacy_models)}; those configured rates are unverified."
                if legacy_calls else ""
            )
            st.warning(
                f"{usage['unscoped_calls']} historical calls have no run ID and cannot be "
                f"assigned to one full run. Gemini log entries: {gemini_calls} calls, "
                f"{gemini_input:,} input and {gemini_output:,} output tokens; configured "
                f"Standard paid-rate estimate ${gemini_cost:.4f}, before unrecorded thought "
                f"tokens.{legacy_note}"
            )
        if usage["missing_thoughts"]:
            st.caption(
                f"{usage['missing_thoughts']} usage rows lack a separate thought-token field; "
                "historical Gemini cost estimates may be understated."
            )
        if usage["unpriced"]:
            st.error("No configured token rates for: " + ", ".join(usage["unpriced"]))

    st.markdown('<div class="section-label">Trust and interpretation notes</div>', unsafe_allow_html=True)
    with st.container(border=True):
        st.markdown(
            "- The visible practice-label split was used during development; no hidden-set score is available.\n"
            "- Nine of 101 bug reports have no safe client attribution, so their MRR is not credited.\n"
            "- Unpaid Gemini service may use submitted content to improve products and may involve human review. "
            "Do not send sensitive, confidential, or personal client data through unpaid service.\n"
            "- Paid-service prompts are not used to improve products under the cited terms, but may be retained "
            "briefly for safety/security; confirm the actual project tier and approved vendor terms.\n"
            "- Cost estimates use configured token rates; confirm the billing tier, current prices, and approved data terms."
        )

st.caption("Numbers and rankings are computed in code from the read-only source data. Text interpretation is model-assisted; flagged rows need human review.")
