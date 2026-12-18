"""Generate a private, candid founder-interview preparation guide."""
from pathlib import Path
import os
import sys
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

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

from eval.eval_t3_calls import evaluate as evaluate_calls
from scripts.generate_brief import load_facts, pct
from src import config


OUT_PDF = config.OUT / "private_founder_interview_prep.pdf"
INK = colors.HexColor("#18312e")
GREEN = colors.HexColor("#187b66")
MUTED = colors.HexColor("#586963")
PALE = colors.HexColor("#edf5f0")
PALE_RED = colors.HexColor("#fff0e9")
GRID = colors.HexColor("#d5e0d9")
WHITE = colors.white

styles = getSampleStyleSheet()
styles.add(ParagraphStyle(
    name="Cover", parent=styles["Title"], fontName="Helvetica-Bold",
    fontSize=26, leading=31, textColor=INK, alignment=TA_LEFT, spaceAfter=8,
))
styles.add(ParagraphStyle(
    name="H1p", parent=styles["Heading1"], fontName="Helvetica-Bold",
    fontSize=18, leading=22, textColor=INK, spaceAfter=8,
))
styles.add(ParagraphStyle(
    name="H2p", parent=styles["Heading2"], fontName="Helvetica-Bold",
    fontSize=11, leading=14, textColor=GREEN, spaceBefore=5, spaceAfter=4,
))
styles.add(ParagraphStyle(
    name="Bodyp", parent=styles["BodyText"], fontSize=8.7,
    leading=12.2, textColor=INK, spaceAfter=4,
))
styles.add(ParagraphStyle(
    name="Smallp", parent=styles["BodyText"], fontSize=7.1,
    leading=9.4, textColor=MUTED, spaceAfter=3,
))
styles.add(ParagraphStyle(
    name="Cellp", parent=styles["BodyText"], fontSize=7.1,
    leading=9.3, textColor=INK,
))
styles.add(ParagraphStyle(
    name="Headp", parent=styles["BodyText"], fontName="Helvetica-Bold",
    fontSize=7.2, leading=9, textColor=WHITE,
))
styles.add(ParagraphStyle(
    name="Calloutp", parent=styles["BodyText"], fontName="Helvetica-Bold",
    fontSize=10.4, leading=14, textColor=INK, spaceAfter=4,
))
styles.add(ParagraphStyle(
    name="Centerp", parent=styles["BodyText"], fontName="Helvetica-Bold",
    fontSize=18, leading=21, textColor=INK, alignment=TA_CENTER,
))


def para(text, style="Bodyp"):
    return Paragraph(escape(str(text)), styles[style])


def rich(text, style="Bodyp"):
    return Paragraph(text, styles[style])


def make_table(rows, widths, header=True):
    cells = []
    for row_index, row in enumerate(rows):
        style = "Headp" if header and row_index == 0 else "Cellp"
        cells.append([
            cell if isinstance(cell, Paragraph) else para(cell, style)
            for cell in row
        ])
    table = Table(cells, colWidths=widths, repeatRows=1 if header else 0, hAlign="LEFT")
    commands = [
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("GRID", (0, 0), (-1, -1), 0.35, GRID),
    ]
    if header:
        commands += [
            ("BACKGROUND", (0, 0), (-1, 0), INK),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [WHITE, PALE]),
        ]
    else:
        commands += [("ROWBACKGROUNDS", (0, 0), (-1, -1), [PALE, WHITE])]
    table.setStyle(TableStyle(commands))
    return table


def page_chrome(canvas, doc):
    canvas.saveState()
    width, _ = A4
    canvas.setStrokeColor(GRID)
    canvas.line(18 * mm, 15 * mm, width - 18 * mm, 15 * mm)
    canvas.setFont("Helvetica", 7)
    canvas.setFillColor(MUTED)
    canvas.drawString(18 * mm, 10 * mm, "PRIVATE INTERVIEW PREP  /  NOT A SUBMISSION")
    canvas.drawRightString(width - 18 * mm, 10 * mm, f"{doc.page}")
    canvas.restoreState()


def build_pdf():
    facts = load_facts()
    t3, review = facts["t3_accuracy"]
    t4 = facts["t4_accuracy"]
    calls = evaluate_calls("holdout")
    page_width, _ = A4
    content_width = page_width - 36 * mm
    doc = BaseDocTemplate(
        str(OUT_PDF), pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm,
        topMargin=16 * mm, bottomMargin=20 * mm,
        title="Private founder interview preparation",
        author="Passionfruit AI Ops",
    )
    frame = Frame(doc.leftMargin, doc.bottomMargin, doc.width, doc.height, id="body")
    doc.addPageTemplates([PageTemplate(id="prep", frames=[frame], onPage=page_chrome)])
    story = []

    # Page 1: assessment and evidence.
    story += [
        Spacer(1, 5 * mm),
        para("PRIVATE COACHING DOCUMENT  /  FOUNDER-STYLE REVIEW", "H2p"),
        rich("Know what works.<br/>Be candid about what doesn't.", "Cover"),
        para(
            "An interview guide for explaining the client-intake and bug-triage system "
            "clearly, defending the evidence, and showing a credible path to production.",
            "Smallp",
        ),
        Spacer(1, 3 * mm),
    ]
    score = Table(
        [[para("7 / 10", "Centerp"), para("4 / 10", "Centerp")],
         [para("Take-home prototype readiness", "Smallp"),
          para("Production readiness today", "Smallp")]],
        colWidths=[content_width / 2] * 2,
        style=TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), PALE),
            ("BOX", (0, 0), (-1, -1), 0.7, GRID),
            ("INNERGRID", (0, 0), (-1, -1), 0.4, GRID),
            ("ALIGN", (0, 0), (-1, -1), "CENTER"),
            ("TOPPADDING", (0, 0), (-1, -1), 7),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ]),
    )
    story += [
        score,
        Spacer(1, 2 * mm),
        make_table([
            ["Dimension", "Score", "Founder interpretation"],
            ["End-to-end functionality", "8/10", "Both tasks run; outputs and dashboard are delivered."],
            ["Evidence / evaluation", "5/10", "Corrected metrics and QA exist, but samples are small and not blind."],
            ["Presentation / inspectability", "8/10", "Interactive dossiers expose evidence, rationale and impact."],
            ["Production readiness", "4/10", "No auth, monitored queue, privacy approval or feedback operations."],
        ], [43 * mm, 18 * mm, 113 * mm]),
        Spacer(1, 2 * mm),
        para(
            "This is a reasoned interview rubric, not the employer's score. The prototype "
            "runs end-to-end and now has output-integrity checks. It is not a 10/10 claim: "
            "the hidden labels are unavailable, the visible split is small and was used "
            "during iteration, and production controls are not yet in place.",
            "Bodyp",
        ),
        rich(
            "<b>Interview honesty:</b> adapt the first-person script to what you personally "
            "did and understand. Disclose AI assistance; do not imply you independently "
            "authored or validated work you did not review.",
            "Smallp",
        ),
        para("Evidence you can state precisely", "H2p"),
    ]
    metric_rows = [
        ["Area", "Measured result", "Sample / qualification"],
        ["Client asks", f"Type {pct(t3['ask_type'])}; scope {pct(t3['in_sow'])}; "
         f"deadline {pct(t3['due_date'])}; duplicate {pct(t3['duplicate_of_task'])}; "
         f"urgent {pct(t3['urgent'])}.",
         f"{review['aligned']} labelled asks in the fixed visible split."],
        ["Bug grouping", f"Pairwise P/R/F1 {t4['precision']:.3f}/{t4['recall']:.3f}/"
         f"{t4['f1']:.3f}; issue type {pct(t4['type_accuracy'])}.",
         f"{t4['reports']} reports; {t4['tp']} same-issue pairs out of {t4['pairs']} total pairs."],
        ["Call promises", f"Owner {pct(calls['owner_side'])}; deadline {pct(calls['due_date'])}.",
         f"{calls['labelled']} commitments from 2 held-out calls; wording needs human review."],
        ["Run integrity", "Current output checks pass.",
         "Schemas, source IDs, dates, types, report counts, MRR and rank order."],
    ]
    story += [
        make_table(metric_rows, [26 * mm, 83 * mm, 65 * mm]),
        Spacer(1, 2 * mm),
        rich(
            f"<b>Important:</b> the ${facts['estimated_cost']:.4f} estimate covers "
            f"{facts['cost_scope']} using {facts['pricing_basis']}, not a verified bill. "
            + ("The historical records are not isolated to one end-to-end run. "
               if not os.environ.get("LLM_RUN_ID") else "")
            + ("Historical logs omit thought tokens, so actual paid cost may be higher. "
               if not facts["thinking_tokens_complete"] else "")
            + "The account tier is unknown; confirm it before quoting the amount.",
            "Smallp",
        ),
        PageBreak(),
    ]

    # Page 2: technical explanation, with a speakable script.
    story += [
        para("01  /  EXPLAIN THE SYSTEM", "H2p"),
        para("A simple, technically accurate story", "H1p"),
        rich(
            '<b>Say this:</b> "I built a read-only pipeline for two operations problems. '
            "Gemini interprets mixed-language messages: it splits separate asks, extracts "
            "promises, and groups similar bug reports. Python then checks the model's "
            "suggestions against the source tables, resolves dates from the message or "
            "call date, and calculates every count, client total, ranking, and regression "
            "flag. If evidence or a match is uncertain, it stays visible for review instead "
            "of being silently guessed. The Streamlit dashboard lets a person inspect the "
            'original evidence and download the CSVs. The database is read-only."',
            "Bodyp",
        ),
        para("Decision matrix", "H2p"),
        make_table([
            ["Step", "Model proposes", "Code owns", "Safety check"],
            ["Client messages", "Ask boundaries, category, service item, deadline phrase, urgency cues, duplicate candidate.",
             "SOW membership, date conversion, candidate task ID validation, final urgency rule.",
             "Unknown scope/date/task stays blank or is flagged."],
            ["Call transcripts", "Promise, owner side, evidence quote, raw deadline phrase.",
             "Quote-in-transcript validation and date resolution from call date.",
             "No quote or vague date means review, not invented certainty."],
            ["Bug channel", "Issue clusters, title/type, likely shipped fix.",
             "ID validation, client matches, distinct-client MRR, ranking and regression dates.",
             "Unmatched client receives no guessed MRR; source report remains inspectable."],
        ], [26 * mm, 55 * mm, 57 * mm, 36 * mm]),
        para("Useful technical terms - explained simply", "H2p"),
        make_table([
            ["Term", "Plain meaning in this project"],
            ["Character TF-IDF + cosine", "A spelling-tolerant text similarity method that finds a few likely duplicate tasks; it does not make the final decision by itself."],
            ["RapidFuzz", "A fuzzy string matcher used to find client names in bug text. Conservative matches reduce false client attribution."],
            ["Pairwise F1", "For each pair of labelled reports, asks whether they belong to the same issue; combines grouping precision and recall."],
            ["Deterministic metric", "A repeatable number calculated from rows by code, not generated by the language model."],
            ["Human-in-the-loop", "A person reviews uncertain cases, corrects them, and those corrections become labelled evaluation data."],
        ], [42 * mm, 132 * mm]),
        PageBreak(),
    ]

    # Page 3: founder objections and honest answers.
    story += [
        para("02  /  FOUNDER RED FLAGS", "H2p"),
        para("What a skeptical founder will notice", "H1p"),
        make_table([
            ["Risk", "Why it matters", "Honest answer / mitigation"],
            ["No hidden-set score",
             'The team cannot claim 100% or "passed the unseen 30%." The split has only 54 asks, 29 bug reports and 5 commitments.',
             "Call current numbers visible-label development metrics. Freeze the pipeline and get a fresh, sealed sample labelled independently."],
            ["Perfect bug score is small",
             f"Pairwise F1=1.000 on {t4['reports']} reports means {t4['tp']} positive same-issue pairs and "
             f"{t4['pairs'] - t4['tp']} different-issue pairs matched; it can still fail on new wording or clients.",
             "Report sample size, use time/client/channel holdouts, bootstrap confidence intervals, and score more labelled examples."],
            ["Client impact can be understated",
             f"{facts['unmatched']}/{facts['reports']} bug reports have no safe client attribution.",
              "These report texts contain no client names, so an alias map cannot safely resolve them. Keep MRR uncredited until source metadata or verified client context exists."],
            ["Review flag is not calibrated",
             f"{review['flagged']}/{review['total']} labelled asks were flagged; it caught {review['flagged_caught']}/{review['all_errors']} asks with at least one error.",
             "Treat as a routing heuristic, not a probability. Tune on a training split, then calibrate and validate on a new locked sample."],
            ["Cost is not a bill",
             f"{facts['input_tokens']:,} input and {facts['output_tokens']:,} output tokens across "
             f"{facts['call_count']} logged calls ({facts['cost_scope']}).",
             f"Configured rates estimate ${facts['estimated_cost']:.4f} using {facts['pricing_basis']}; "
             + ("the historical records are not a single-run total. "
                if not os.environ.get("LLM_RUN_ID") else "")
             + ("historical logs omit thought tokens. " if not facts["thinking_tokens_complete"] else "")
             + "The actual account tier is unknown. Verify billing and use provider-reported usage."],
            ["SOW scope is narrower than capacity",
             "An item found in the SOW catalogue does not prove monthly quantity remains or that the work is approved.",
             "Describe current output as catalogue membership only. A capacity decision needs an authoritative usage ledger and approval policy."],
            ["Prototype is not deployed",
             "Local dashboard has no production authentication, monitoring, queue, audit log, or write-back workflow.",
             "Keep database read-only. Add access control, secrets management, reviewer queue, observability and staged rollout before launch."],
            ["Credential exposure",
             "Database/model credentials were shared during setup.",
             "Rotate both before any public demo or deployment; move secrets to a secret manager and keep them out of source/logs."],
            ["Client-data privacy",
             "Google's unpaid Gemini service may use prompts to improve products and human reviewers may process them; terms say not to submit sensitive, confidential or personal data.",
             "Use only an approved paid/enterprise service for real client text; review the DPA and limited safety-retention terms, redact IDs, restrict local cache/log access and document residency."],
        ], [34 * mm, 62 * mm, 78 * mm]),
        Spacer(1, 2 * mm),
        rich(
            '<b>Best framing:</b> "I can show the measurable prototype and its limits. '
            'I will not claim the hidden-set score because I never saw those labels."',
            "Calloutp",
        ),
        PageBreak(),
    ]

    # Page 4: hurdles, score improvement and 100% plan.
    story += [
        para("03  /  HOW I SOLVED IT", "H2p"),
        para("Tell the engineering story - not just the happy path", "H1p"),
        make_table([
            ["Hurdle", "Diagnosis", "What I changed / learned"],
            ["Database would not connect",
             "The direct hostname resolved to IPv6 but this network had no IPv6 route.",
             "Used the correct regional session pooler and read-only access. No writes were made."],
            ["First model was unavailable / slow",
             "The configured Groq model returned 404; one-message-at-a-time processing was too slow.",
             "Verified Gemini, batched messages ten at a time, and logged usage. The provider switch should be verified before every real run."],
            ["Date roll-over was wrong",
             'A December call saying "5 Jan" could resolve to the wrong year.',
             "Anchored interpretation to the source date, handled forward month/year rollover, and flagged unresolved phrases."],
            ["Evaluator missed deadlines",
             "Ground truth stored the label as `commitment_due`; the evaluator looked for `due_date`.",
             "Mapped the schema correctly. Deadline accuracy is now measured at 98.1% on 54 labelled asks."],
            ["Missing rows could inflate scores",
             "Some evaluators used only aligned rows in the denominator.",
             "Count missing labelled predictions as wrong; report coverage separately; add output integrity checks."],
            ["Dashboard crashed on quote rendering",
             "`st.quote()` is not a supported Streamlit API in the installed version.",
             "Switched to `st.text()` for evidence and verified an interactive commitment dossier."],
        ], [37 * mm, 59 * mm, 78 * mm]),
        para("A credible path toward 10/10 evidence and launch quality", "H2p"),
        make_table([
            ["Phase", "Action", "Exit criterion"],
            ["1 - Freeze", "Version prompts, model ID, rules, thresholds, data snapshot and code hash.",
             "Reproducible run; no tuning on sealed labels."],
            ["2 - Label", "Sample across language, channel, client, ask type, issue type and hard negatives; double-label and adjudicate disagreements.",
             "Agreement measured; ambiguous cases have an explicit policy."],
            ["3 - Blind eval", "Keep a new test set inaccessible until decisions are frozen; report coverage, precision/recall/F1, exact dates and confidence intervals.",
             "No hidden-set claims until ground truth is scored."],
            ["4 - Improve", "Tune prompts/rules on train/tune only; review false negatives and false positives by category.",
             "Pre-agreed risk thresholds met on the untouched test and reviewed by operations."],
            ["5 - Operate", "Human approval before writes; audit trail, secrets rotation, monitoring, retries, cost/latency budgets and rollback.",
             "Pilot with sampled review; expand only after sustained quality."],
        ], [26 * mm, 91 * mm, 57 * mm]),
        Spacer(1, 2 * mm),
        para(
            "100% accuracy cannot be promised honestly without exhaustive ground truth, "
            "and even then it only describes that test set. The practical target is high "
            "recall on costly urgent issues, high precision for automatic actions, calibrated "
            "abstention, and human review for uncertain cases.",
            "Bodyp",
        ),
        PageBreak(),
    ]

    # Page 5: demo, Q&A and glossary.
    story += [
        para("04  /  INTERVIEW CHEAT SHEET", "H2p"),
        para("A four-minute walkthrough and strong answers", "H1p"),
        make_table([
            ["Time", "Show", "Explain"],
            ["0:00-0:40", "Overview KPIs",
             "200 messages became 223 separate asks; 8 calls produced 14 commitments; 101 reports became 14 ranked issue groups."],
            ["0:40-1:35", "Client asks + a dossier",
             "Show the source text, model interpretation, SOW result, due date, duplicate and review reason."],
            ["1:35-2:35", "Bug ranking + one report",
             "Explain unique-client MRR, source reports, matched fix and possible regression; disclose unmatched clients."],
            ["2:35-3:10", "Call commitments",
             "Show who promised what and the transcript quote. Owner/date metrics use only five labelled holdout commitments."],
            ["3:10-4:00", "Validation + limitations",
             "Show output checks and sample sizes. State that hidden-set performance is unknown."],
        ], [21 * mm, 55 * mm, 98 * mm]),
        para("Likely questions", "H2p"),
        make_table([
            ["Question", "Answer you can give"],
            ["Did this pass the hidden 30%?",
             '"I cannot know. I did not receive those labels. My reported numbers are on the visible labelled development split, and that split is not a sealed independent test."'],
            ["Why use an LLM at all?",
             '"Language is messy: one message can contain multiple requests, Hinglish and implied commitments. The model interprets that text; deterministic code owns dates, IDs and arithmetic."'],
            ["Why is the bug score perfect?",
             '"It is 1.000 pairwise F1 on 29 labelled reports. That is a promising signal, not proof of generalization. I would test a larger, fresh, channel/client-held-out sample."'],
            ["How do you get to 100%?",
             '"I would not promise 100%. I would freeze a blind test set, label representative edge cases, tune only on development data, measure per-class errors and abstain on uncertain cases."'],
            ["What would you do next?",
             '"Rotate credentials; secure a sealed labelled test set; improve client alias matching and review calibration; add monitoring and a human approval queue; then run a limited pilot."'],
        ], [46 * mm, 128 * mm]),
        para("Keep these three lines in mind", "H2p"),
        rich(
            "<b>1.</b> Model reads; code counts.<br/>"
            "<b>2.</b> Evidence and uncertainty stay visible.<br/>"
            "<b>3.</b> Strong visible metrics are not a hidden-set guarantee.",
            "Bodyp",
        ),
        para(
            "Prototype score: 7/10 for a take-home build; production score: 4/10 until "
            "validation, security and operating controls are completed. The added evaluator "
            "and CSV integrity gate improve engineering confidence, but cannot create missing "
            "ground truth.",
            "Smallp",
        ),
    ]

    OUT_PDF.parent.mkdir(exist_ok=True)
    doc.build(story)
    print(f"Generated private interview guide: {OUT_PDF}")


if __name__ == "__main__":
    build_pdf()
