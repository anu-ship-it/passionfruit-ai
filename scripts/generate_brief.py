"""Generate a round-ready PDF handout from pipeline outputs and label evaluations."""
import itertools
import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pandas as pd
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    BaseDocTemplate,
    Frame,
    PageBreak,
    PageTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
)
from reportlab.graphics.shapes import Drawing, Rect, String

from eval.eval_t3 import score_predictions
from src import config, db


OUT_PDF = config.OUT / "passionfruit_ops_brief.pdf"
GREEN = colors.HexColor("#137c68")
DARK = colors.HexColor("#142d2a")
MUTED = colors.HexColor("#63736e")
PALE = colors.HexColor("#eff6f0")
LINE = colors.HexColor("#dce6df")
WHITE = colors.white

styles = getSampleStyleSheet()
styles.add(ParagraphStyle(
    name="CoverTitle", parent=styles["Title"], fontName="Helvetica-Bold",
    fontSize=28, leading=33, textColor=DARK, alignment=TA_LEFT, spaceAfter=8,
))
styles.add(ParagraphStyle(
    name="Deck", parent=styles["Normal"], fontSize=11, leading=16,
    textColor=MUTED, spaceAfter=9,
))
styles.add(ParagraphStyle(
    name="H1x", parent=styles["Heading1"], fontName="Helvetica-Bold",
    fontSize=20, leading=24, textColor=DARK, spaceBefore=1, spaceAfter=10,
))
styles.add(ParagraphStyle(
    name="H2x", parent=styles["Heading2"], fontName="Helvetica-Bold",
    fontSize=12, leading=15, textColor=GREEN, spaceBefore=7, spaceAfter=5,
))
styles.add(ParagraphStyle(
    name="Bodyx", parent=styles["BodyText"], fontSize=9, leading=13,
    textColor=DARK, spaceAfter=5,
))
styles.add(ParagraphStyle(
    name="Smallx", parent=styles["BodyText"], fontSize=7.5, leading=10,
    textColor=MUTED, spaceAfter=2,
))
styles.add(ParagraphStyle(
    name="TableHeadx", parent=styles["BodyText"], fontName="Helvetica-Bold",
    fontSize=7.5, leading=9.5, textColor=WHITE,
))
styles.add(ParagraphStyle(
    name="TableCellx", parent=styles["BodyText"], fontSize=7.2, leading=9.2,
    textColor=DARK,
))
styles.add(ParagraphStyle(
    name="Metricx", parent=styles["BodyText"], fontName="Helvetica-Bold",
    fontSize=19, leading=22, textColor=DARK, alignment=TA_CENTER,
))
styles.add(ParagraphStyle(
    name="MetricLabelx", parent=styles["BodyText"], fontSize=7.3, leading=9,
    textColor=MUTED, alignment=TA_CENTER,
))


def p(text, style="Bodyx"):
    return Paragraph(str(text), styles[style])


def pct(value):
    return f"{value * 100:.1f}%"


def as_bool(series):
    return series.astype(str).str.strip().str.lower().isin({"true", "t", "1", "yes"})


def score_t3():
    labels = db.load("train_labels", "t3_message_labels").copy()
    pred = pd.read_csv(config.OUT / "t3_asks.csv", dtype=str, keep_default_na=False)
    split = json.loads((config.ROOT / "eval" / "split.json").read_text(encoding="utf-8"))
    holdout = set(split["t3_messages"]["holdout"])
    labels["msg_id"] = labels["msg_id"].astype(str)
    labels["ask_no"] = labels["ask_no"].astype(str)
    labels = labels[labels["msg_id"].isin(holdout)]
    scored = score_predictions(labels, pred)
    metrics = scored["metrics"]
    errors = scored["errors"]
    flagged = scored["flagged"]
    review = {
        "flagged": int(flagged.sum()),
        "total": scored["labelled"],
        "flagged_error": float(errors[flagged].mean()) if flagged.any() else 0,
        "unflagged_error": float(errors[~flagged].mean()) if (~flagged).any() else 0,
        "flagged_caught": int(errors[flagged].sum()),
        "all_errors": int(errors.sum()),
    }
    review["aligned"] = scored["aligned"]
    return metrics, review


def _report_members(frame):
    return {str(rid): set(group["issue_id"].astype(str))
            for rid, group in frame.groupby("report_id")}


def score_t4():
    labels = db.load("train_labels", "t4_report_labels").copy()
    pred = pd.read_csv(config.OUT / "t4_reports.csv", dtype=str, keep_default_na=False)
    split = json.loads((config.ROOT / "eval" / "split.json").read_text(encoding="utf-8"))
    holdout = set(split["t4_reports"]["holdout"])
    labels["report_id"] = labels["report_id"].astype(str)
    labels = labels[labels["report_id"].isin(holdout)]
    gold, predicted = _report_members(labels), _report_members(pred)
    ids = sorted(gold)
    missing = sorted(set(gold) - set(predicted))
    tp = fp = fn = 0
    for a, b in itertools.combinations(ids, 2):
        g = bool(gold[a] & gold[b])
        predicted_a, predicted_b = predicted.get(a, set()), predicted.get(b, set())
        predicted_together = bool(predicted_a & predicted_b) and "UNASSIGNED" not in (
            predicted_a | predicted_b
        )
        tp += int(g and predicted_together)
        fp += int(not g and predicted_together)
        fn += int(g and not predicted_together)
    precision = tp / (tp + fp) if tp + fp else 0
    recall = tp / (tp + fn) if tp + fn else 0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0

    gt = labels.groupby("report_id")["issue_type"].agg(lambda s: set(s.astype(str)))
    pt = pred.groupby("report_id")["issue_type"].agg(lambda s: set(s.astype(str)))
    single = [rid for rid in ids if len(gt.get(rid, set())) == 1]
    type_correct = sum(
        len(pt.get(rid, set())) == 1 and gt[rid] == pt[rid]
        for rid in single
    )
    type_acc = (type_correct / len(single)) if single else 0
    return {"precision": precision, "recall": recall, "f1": f1,
            "type_accuracy": type_acc, "reports": len(ids),
            "pairs": len(ids) * (len(ids) - 1) // 2,
            "aligned": len(ids) - len(missing), "missing": len(missing),
            "type_samples": len(single), "tp": tp, "fp": fp, "fn": fn}


def load_facts():
    asks = pd.read_csv(config.OUT / "t3_asks.csv", dtype=str, keep_default_na=False)
    calls = pd.read_csv(config.OUT / "t3_commitments.csv", dtype=str, keep_default_na=False)
    issues = pd.read_csv(config.OUT / "t4_issues.csv", dtype=str, keep_default_na=False)
    report_labels = pd.read_csv(config.OUT / "t4_reports.csv", dtype=str, keep_default_na=False)
    asks_src = db.load("t3_intake", "messages")
    calls_src = db.load("t3_intake", "call_transcripts")
    reports_src = db.load("t4_bugs", "slack_reports")
    debug_clients = pd.read_csv(config.OUT / "t4_client_matches_debug.csv",
                                dtype=str, keep_default_na=False)
    unmatched = int(debug_clients["client_ids"].eq("").sum())
    debug_issue = pd.read_csv(config.OUT / "t4_issues_debug.csv",
                              dtype=str, keep_default_na=False)
    regression_count = int(issues["possible_regression"].map(
        lambda value: str(value).strip().lower() in {"true", "t", "1"}
    ).sum())
    usage_rows = []
    usage_file = config.LOGS / "llm_usage.jsonl"
    if usage_file.exists():
        for line in usage_file.read_text(encoding="utf-8").splitlines():
            if not line:
                continue
            usage_rows.append(json.loads(line))
    run_id = os.environ.get("LLM_RUN_ID")
    if run_id:
        cost_rows = [row for row in usage_rows if row.get("run_id") == run_id]
        if not cost_rows:
            raise ValueError(f"No usage records found for LLM_RUN_ID={run_id!r}")
        cost_scope = f"run {run_id}"
    else:
        cost_rows = [
            row for row in usage_rows
            if row.get("model") == config.MODEL_FAST and row.get("tag") in {
                "t3_asks", "t3_calls", "t4_group",
            }
        ]
        cost_scope = "unscoped Gemini task calls in the historical log"
    input_tokens = sum(int(row.get("input_tokens", 0)) for row in cost_rows)
    output_tokens = sum(int(row.get("output_tokens", 0)) for row in cost_rows)
    estimated_cost = 0.0
    for row in cost_rows:
        model = row["model"]
        if model not in config.PRICES:
            raise KeyError(f"No pricing configured for {model!r}")
        input_rate, output_rate = config.PRICES[model]
        estimated_cost += (
            int(row.get("input_tokens", 0)) * input_rate
            + int(row.get("output_tokens", 0)) * output_rate
        ) / 1_000_000
    pricing_basis = (
        "Gemini Standard paid-tier pricing ($0.30/M input; $2.50/M output)"
        if all(row.get("model") == config.MODEL_FAST for row in cost_rows)
        else "configured per-model rates"
    )
    thinking_tokens_complete = bool(cost_rows) and all(
        "thinking_tokens" in row for row in cost_rows
    )
    thinking_tokens = sum(int(row.get("thinking_tokens", 0)) for row in cost_rows)
    call_count = len(cost_rows)
    top = issues.copy()
    top["mrr"] = pd.to_numeric(top["mrr_affected"], errors="coerce").fillna(0)
    top = top.sort_values(["mrr", "report_count"], ascending=False)
    return {
        "messages": len(asks_src),
        "asks": len(asks),
        "calls": len(calls_src),
        "commitments": len(calls),
        "reports": reports_src["report_id"].nunique(),
        "report_assignments": len(report_labels),
        "issues": len(issues),
        "review": int(asks_debug_review_count()),
        "urgent": int(as_bool(asks["urgent"]).sum()),
        "regressions": regression_count,
        "unmatched": unmatched,
        "top": top.head(5),
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "thinking_tokens": thinking_tokens,
        "thinking_tokens_complete": thinking_tokens_complete,
        "call_count": call_count,
        "estimated_cost": estimated_cost,
        "cost_scope": cost_scope,
        "pricing_basis": pricing_basis,
        "t3_accuracy": score_t3(),
        "t4_accuracy": score_t4(),
    }


def asks_debug_review_count():
    debug = pd.read_csv(config.OUT / "t3_asks_debug.csv", dtype=str, keep_default_na=False)
    return as_bool(debug["needs_review"]).sum()


def table(rows, widths, header=True, repeat=1):
    cooked = []
    for row_index, row in enumerate(rows):
        style = "TableHeadx" if header and row_index == 0 else "TableCellx"
        cooked.append([cell if isinstance(cell, (Paragraph, Drawing)) else p(cell, style)
                       for cell in row])
    tbl = Table(cooked, colWidths=widths, repeatRows=repeat if header else 0, hAlign="LEFT")
    commands = [
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ("GRID", (0, 0), (-1, -1), 0.35, LINE),
    ]
    if header:
        commands += [
            ("BACKGROUND", (0, 0), (-1, 0), DARK),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [WHITE, PALE]),
        ]
    else:
        commands += [("ROWBACKGROUNDS", (0, 0), (-1, -1), [WHITE, PALE])]
    tbl.setStyle(TableStyle(commands))
    return tbl


def metric_cards(items, widths):
    cells = []
    for value, label in items:
        cells.append(Table([[p(value, "Metricx")], [p(label, "MetricLabelx")]],
                           colWidths=[widths[0] - 4], style=TableStyle([
                               ("BACKGROUND", (0, 0), (-1, -1), PALE),
                               ("BOX", (0, 0), (-1, -1), 0.7, LINE),
                               ("TOPPADDING", (0, 0), (-1, -1), 8),
                               ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
                           ])))
    row = Table([cells], colWidths=widths, hAlign="LEFT")
    row.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 0),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING", (0, 0), (-1, -1), 0),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
    ]))
    return row


def top_issue_chart(top):
    width, row_h = 490, 17
    height = len(top) * row_h + 18
    drawing = Drawing(width, height)
    max_value = float(top["mrr"].max()) if len(top) else 1
    for i, row in enumerate(top.itertuples(index=False)):
        y = height - (i + 1) * row_h
        label = str(row.issue_title)
        if len(label) > 40:
            label = label[:37] + "..."
        drawing.add(String(0, y + 3, label, fontName="Helvetica", fontSize=7.7, fillColor=DARK))
        value = float(row.mrr)
        bar_x, bar_max = 212, 220
        bar_w = bar_max * value / max_value
        drawing.add(Rect(bar_x, y, bar_w, 10, fillColor=GREEN, strokeColor=None))
        drawing.add(String(bar_x + bar_w + 4, y + 2, f"${value:,.0f}", fontSize=7, fillColor=MUTED))
    return drawing


def page_chrome(canvas, doc):
    canvas.saveState()
    page_w, page_h = A4
    canvas.setStrokeColor(LINE)
    canvas.setLineWidth(0.6)
    canvas.line(18 * mm, 15 * mm, page_w - 18 * mm, 15 * mm)
    canvas.setFont("Helvetica", 7.5)
    canvas.setFillColor(MUTED)
    canvas.drawString(18 * mm, 10 * mm, "PASSIONFRUIT  /  OPS INTELLIGENCE")
    canvas.drawRightString(page_w - 18 * mm, 10 * mm, f"ROUND BRIEF  ·  {doc.page}")
    canvas.restoreState()


def build_pdf():
    facts = load_facts()
    t3, review = facts["t3_accuracy"]
    t4 = facts["t4_accuracy"]
    page_w, _ = A4
    content_w = page_w - 36 * mm
    doc = BaseDocTemplate(
        str(OUT_PDF), pagesize=A4,
        leftMargin=18 * mm, rightMargin=18 * mm,
        topMargin=17 * mm, bottomMargin=20 * mm,
        title="Passionfruit Ops Intelligence - Round Brief",
        author="Passionfruit AI Ops",
    )
    frame = Frame(doc.leftMargin, doc.bottomMargin, doc.width, doc.height, id="body")
    doc.addPageTemplates([PageTemplate(id="brief", frames=[frame], onPage=page_chrome)])
    story = []

    # Page 1: Executive summary.
    story += [
        Spacer(1, 10 * mm),
        p("OPERATIONS AUTOMATION  /  EXECUTIVE BRIEF", "H2x"),
        p("From client messages to<br/>clear engineering priorities", "CoverTitle"),
        p("A read-only, model-assisted workflow for turning mixed-language client asks into action and noisy bug reports into a ranked issue backlog.", "Deck"),
        Spacer(1, 4 * mm),
    ]
    card_w = [content_w / 4] * 4
    story.append(metric_cards([
        (f"{facts['asks']}", "CLIENT ASKS"),
        (f"{facts['commitments']}", "CALL COMMITMENTS"),
        (f"{facts['issues']}", "GROUPED ISSUES"),
        (f"{facts['reports']}", "BUG REPORTS"),
    ], card_w))
    story += [
        Spacer(1, 6 * mm),
        p("Bottom line", "H2x"),
        p(
            "The workflow completed both tasks end-to-end and produced downloadable CSVs plus an interactive dashboard. "
            "Visible held-out practice results are strong, especially for scope, urgency and report grouping. "
            "They do <b>not</b> establish a score on the hidden 30%; that data was unavailable to us.",
            "Bodyx",
        ),
        p("Ranked issue impact · top five by affected-client MRR", "H2x"),
        top_issue_chart(facts["top"]),
        Spacer(1, 3 * mm),
        p(
            f"Top issue exposure: ${float(facts['top'].iloc[0]['mrr']):,.0f} MRR. "
            f"{facts['regressions']} issue groups are marked as possible regressions after shipped fixes.",
            "Smallx",
        ),
        PageBreak(),
    ]

    # Page 2: Architecture and decision matrix.
    story += [
        p("01  /  SOLUTION DESIGN", "H2x"),
        p("A hybrid model + deterministic rules pipeline", "H1x"),
        p(
            "<b>Gemini 3.5 Flash Lite</b> interprets text where language and context matter. "
            "<b>Python</b> validates that interpretation and calculates every date, count, client total, ranking and regression flag. "
            "The database account was used only to read the supplied schemas.",
            "Bodyx",
        ),
        p("Decision matrix", "H2x"),
    ]
    decision_rows = [
        ["Stage", "Model proposes / interprets", "Code validates / decides", "When uncertain"],
        ["Client messages", "Split asks; label type; identify SOW item/task candidate; extract raw deadline and urgency cues.",
         "Verify SOW item against the client's list; shortlist open tasks with character TF-IDF; only accept candidate IDs; resolve dates in IST.",
         "Blank/flag unresolved date, weak duplicate, low confidence or SOW mismatch."],
        ["Call transcripts", "Extract commitments, owner side, quote and raw due phrase.",
         "Check evidence quote exists in transcript; convert date phrase using call date as anchor.",
         "Keep due date blank and flag vague dates or unverifiable quotes."],
        ["Bug reports", "Group reports by likely underlying issue; name/type issues; suggest shipped fix.",
         "Validate report/fix IDs; match client names; count unique clients; sum MRR; rank; compare report/fix dates.",
         "Leave reports unassigned or MRR uncredited rather than inventing a match."],
    ]
    story.append(table(decision_rows, [24 * mm, 49 * mm, 57 * mm, 44 * mm]))
    story += [
        Spacer(1, 4 * mm),
        p("Supporting methods", "H2x"),
        p(
            "<b>Duplicate candidates:</b> character n-gram TF-IDF with cosine similarity, top 5 open tasks, "
            "minimum accepted score 0.25. <b>Bug client matching:</b> exact/partial name plus RapidFuzz threshold 90. "
            "<b>Ranking:</b> distinct affected clients' MRR descending, then report count. A client is counted once per issue.",
            "Bodyx",
        ),
        p(
            "<b>Review matrix:</b> model ambiguity / date not safely resolvable / unknown SOW or ID / unmatched client "
            "→ preserve the evidence, mark the reason, avoid a confident guess, and route to a person.",
            "Bodyx",
        ),
        PageBreak(),
    ]

    # Page 3: Measured scorecard.
    story += [
        p("02  /  VALIDATION", "H2x"),
        p("What the practice holdout says", "H1x"),
        p(
            "Metrics below are computed by code by joining predictions to the labelled holdout IDs. "
            "They measure the visible practice labels only; they are not a proxy guarantee for the unseen 30%.",
            "Bodyx",
        ),
    ]
    score_rows = [
        ["Task / metric", "Holdout result", "How to read it"],
        ["T3 ask type accuracy", pct(t3["ask_type"]), f"Aligned/missing rows count against {review['total']} labelled asks."],
        ["T3 in-SOW accuracy", pct(t3["in_sow"]), "Scope label matched the practice answer."],
        ["T3 due-date accuracy", pct(t3["due_date"]), "Deadline date matched, including blank/no-deadline labels."],
        ["T3 duplicate accuracy", pct(t3["duplicate_of_task"]), "Open-task duplicate ID matched."],
        ["T3 urgency accuracy", pct(t3["urgent"]), "Urgent / not-urgent label matched."],
        ["T4 pairwise precision / recall / F1",
         f"{t4['precision']:.3f} / {t4['recall']:.3f} / {t4['f1']:.3f}",
         f"{t4['aligned']}/{t4['reports']} aligned; {t4['tp']} positive pairs / "
         f"{t4['pairs']} total report pairs."],
        ["T4 issue-type accuracy", f"{pct(t4['type_accuracy'])} (n={t4['type_samples']})",
         "Correct type on all single-issue labelled reports; missing outputs count as wrong."],
    ]
    story.append(table(score_rows, [47 * mm, 27 * mm, 100 * mm]))
    story += [
        Spacer(1, 4 * mm),
        p("Review-flag quality", "H2x"),
        p(
            f"{review['flagged']}/{review['total']} labelled holdout asks were flagged. "
            f"Flagged asks had {pct(review['flagged_error'])} error versus {pct(review['unflagged_error'])} "
            f"for unflagged asks; flags caught {review['flagged_caught']} of {review['all_errors']} incorrect asks. "
            "This is a warning that flags help but are not yet a calibrated confidence score.",
            "Bodyx",
        ),
        p("Operational totals", "H2x"),
    ]
    op_rows = [
        ["Client intake", f"{facts['messages']} messages → {facts['asks']} asks; {facts['calls']} calls → {facts['commitments']} commitments."],
        ["Bug triage", f"{facts['reports']} reports → {facts['issues']} issues; {facts['report_assignments']} report-to-issue assignments (one report is multi-issue)."],
        ["Coverage", f"{facts['unmatched']}/{facts['reports']} bug reports had no safe client match; related MRR may be understated."],
        ["Possible regressions", f"{facts['regressions']} issue groups include reports posted after a matched shipped fix."],
    ]
    story.append(table(op_rows, [37 * mm, 137 * mm], header=False))
    story += [
        Spacer(1, 3 * mm),
        p(
            f"Estimated LLM cost ({facts['cost_scope']}): {facts['input_tokens']:,} input and "
            f"{facts['output_tokens']:,} output tokens across {facts['call_count']} logged calls, "
            f"approximately ${facts['estimated_cost']:.4f} using {facts['pricing_basis']}. "
            "This is not an invoice. "
            + ("The historical records are not isolated to one end-to-end run. "
               if not os.environ.get("LLM_RUN_ID") else "")
            + ("Thought tokens are included in the log." if facts["thinking_tokens_complete"]
               else "Historical usage logs do not include thought-token counts, so the estimate may be low."),
            "Smallx",
        ),
        PageBreak(),
    ]

    # Page 4: hurdles and mitigations.
    story += [
        p("03  /  HURDLES & RESPONSE MATRIX", "H2x"),
        p("What went wrong, what we changed", "H1x"),
    ]
    hurdle_rows = [
        ["Hurdle / symptom", "Diagnosis", "Response and remaining caveat"],
        ["Direct database connection failed",
         "Direct hostname resolved only to IPv6; the machine had no IPv6 route.",
         "Resolved the regional session pooler in ap-northeast-1 and authenticated with the read-only account. No database writes."],
        ["Pooler tenant rejection",
         "Initial regional guesses and user format did not route to the project tenant.",
         "Probed regional pooler hosts; confirmed the correct pooler/tenant by a successful read-only query."],
        ["LLM model unavailable / slow",
         "Starter Groq model returned 404; sequential calls were too slow for 200 messages.",
         "Verified Gemini 3.5 Flash Lite with a live test. Batch 10 messages per call, cutting message calls to 20."],
        ["Deadline year/date ambiguity",
         "A December call with “5 Jan” initially resolved to January of the same year; bare day numbers were ambiguous.",
         "Centralized resolution against the call/message date, applied forward month rollover, and flagged unresolved phrases."],
        ["Urgency overcalled",
         "Model urgency signals treated routine blocked/status asks as urgent.",
         "Calibrated urgency using practice labels and explicit text; visible holdout urgency accuracy is 100%. Validate on new examples."],
        ["Client attribution incomplete",
         f"{facts['unmatched']} of {facts['reports']} reports had no safe client-name match.",
         "Use exact/distinctive/fuzzy matching conservatively; keep unmatched report visible and do not award guessed MRR."],
        ["Review flags not well calibrated",
         "Flagged holdout rows were not more accurate than the unflagged slice; flags missed some errors.",
         "Keep the flag as a routing aid, not a probability. Improve/tune with representative labelled examples and reviewer feedback."],
    ]
    story.append(table(hurdle_rows, [39 * mm, 56 * mm, 79 * mm]))
    story += [
        Spacer(1, 4 * mm),
        p("Security before handover", "H2x"),
        p(
            "Database and model credentials were pasted into the working chat during setup. Rotate both credentials before any external demo or production use; keep secrets in a local ignored .env or secret manager.",
            "Bodyx",
        ),
        PageBreak(),
    ]

    # Page 5: presenter notes, operating plan and caveats.
    story += [
        p("04  /  TOMORROW'S ROUND", "H2x"),
        p("A short, defensible talk track", "H1x"),
        p(
            "<b>Opening:</b> “We built a read-only workflow to turn client communication into structured asks and bug chatter into an engineering priority list. The model interprets language; code owns the dates and numbers.”",
            "Bodyx",
        ),
        p("Suggested 4-minute demo", "H2x"),
    ]
    demo_rows = [
        ["Time", "Show", "Say"],
        ["0:00–0:45", "Overview KPIs + issue impact chart",
         "200 messages generated 223 asks; 101 reports were consolidated into 14 issues."],
        ["0:45–1:45", "Client asks: filter urgent/review, search a message, inspect an ask",
         "Show raw evidence, SOW result, due date, duplicate ID and the reason for review."],
        ["1:45–2:45", "Bug triage: rank by MRR, open an issue, inspect its source reports",
         "Explain unique-client MRR, fix match and possible regression; mention unmatched reports."],
        ["2:45–3:30", "Call commitments and filtered CSV download",
         "Promises are assigned to agency/client and dated by code from the call anchor."],
        ["3:30–4:00", "Validation + limitation",
         "Give holdout metrics, then explicitly say hidden 30% has not been evaluated."],
    ]
    story.append(table(demo_rows, [20 * mm, 64 * mm, 90 * mm]))
    story += [
        Spacer(1, 4 * mm),
        p("Likely questions", "H2x"),
        table([
            ["Question", "Answer"],
            ["Did we pass the hidden 30%?",
             "Unknown. We do not have those examples or their labels. The reported metrics use only the visible labelled holdout."],
            ["What is the “matrix” behind it?",
             "A staged decision matrix: model extraction → rule validation → deterministic aggregation → review queue. Duplicate candidates use char-TF-IDF/cosine; Task 3 and Task 4 use accuracy and pairwise F1/type accuracy respectively."],
            ["Why not let the model count and rank?",
             "Counts, due-date arithmetic, distinct clients, MRR and shipped-fix date comparisons must be reproducible and checkable. Code calculates them from rows."],
            ["What is the biggest current risk?",
             "Review flags are not calibrated and 9 bug reports lack safe client attribution. Hidden-set performance remains unknown; both should be tested before relying on automation."],
        ], [49 * mm, 125 * mm]),
        Spacer(1, 4 * mm),
        p("Files to open during the round", "H2x"),
        p(
            "Dashboard: src/dashboard.py · Outputs: out/t3_asks.csv, out/t3_commitments.csv, "
            "out/t4_reports.csv, out/t4_issues.csv · Full approach and run instructions: README.md",
            "Bodyx",
        ),
    ]

    OUT_PDF.parent.mkdir(exist_ok=True)
    doc.build(story)
    print(f"Generated {OUT_PDF}")


if __name__ == "__main__":
    build_pdf()
