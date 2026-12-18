# Passionfruit take-home: messages to tasks, bug reports to issues

LLM reads and decides; code computes every date, count and MRR total.

## Run (Windows PowerShell)

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env   # edit locally; add DATABASE_URL and GEMINI_API_KEY
$env:LLM_RUN_ID = [guid]::NewGuid().ToString()
python -m src.db              # read source tables into data/*.parquet
python -m eval.split
python -m src.t3.asks
python -m src.t3.calls
python -m src.t4.run
python -m unittest eval.test_eval_t3
python -m eval.eval_t3
python -m eval.eval_t3_calls
python -m eval.eval_t4
python -m eval.check_outputs
python scripts/generate_dashboard_snapshot.py
python -m src.llm             # usage and estimated cost
```

Use one PowerShell window so `LLM_RUN_ID` is inherited by every command; unset it
afterward with `Remove-Item Env:LLM_RUN_ID`. Never commit `.env`. The `make`
shortcuts below require GNU Make; on Windows, the
PowerShell commands above avoid shell-specific recipe differences.

Outputs: `out/t3_asks.csv`, `out/t3_commitments.csv`, `out/t4_reports.csv`, `out/t4_issues.csv`
(`*_debug.csv` files carry flags, evidence and client matches for error analysis).

## Interactive dashboard

After generating the outputs, run:

```bash
streamlit run src/dashboard.py
# or: make dashboard
```

The read-only dashboard has an overview, filterable client-ask queue, ranked bug triage
with report search, regression signals and a safe/unattributed client filter, call commitments,
and a **Quality & cost** page with visible-label field metrics, run-scoped token usage,
review-queue indicators, and privacy caveats. Unmatched bug reports are surfaced without
assigning guessed revenue. It reads generated CSVs from `out/`, optional local parquet caches
from `data/`, and the local token log; it makes no model or database calls. CSV download
buttons export the currently filtered views.

The public hosted bundle contains only the required result CSVs, round brief, and an
aggregate `out/dashboard_snapshot.json`. Raw parquet data, usage logs, debug files,
and the private interview-prep PDF are excluded. As a result, a public deployment
shows aggregate evaluation and usage information but does not expose per-message
review flags or original client message/report text.

For Streamlit Community Cloud, select this repository, branch `main`, and
`src/dashboard.py` as the app file. No database or model secrets are needed for the
published static dashboard. Regenerate its aggregate snapshot after updating outputs:

```powershell
python scripts/generate_dashboard_snapshot.py
```

### Vercel static dashboard

Vercel does not host the Streamlit server directly. This repository includes a
separate static, interactive dashboard built from the generated result CSVs and
aggregate snapshot; it makes no database or model calls and does not include raw
messages, transcripts, reports, debug files, or credentials.

Deploy from the repository root with the Vercel CLI:

```powershell
vercel login
vercel --prod
```

The `vercel.json` build command creates `web/dist` from an explicit allowlist of
public inputs, and `.vercelignore` keeps local caches, source data, logs, debug
files and private documents out of the upload. After regenerating pipeline
outputs or the dashboard snapshot, deploy again to publish the refreshed static data.
The deployment uses Node.js 24 for its dependency-free build script.

## Dashboard screenshots

These screenshots show the [live read-only dashboard](https://passionfruit-ai-ops.vercel.app/).

| Overview | Client asks |
|---|---|
| ![Dashboard overview](docs/screenshots/overview.png) | ![Client asks queue](docs/screenshots/client-asks.png) |

| Quality & cost | Call commitments |
|---|---|
| ![Quality and cost metrics](docs/screenshots/quality-cost.png) | ![Call commitments tracker](docs/screenshots/call-commitments.png) |

### Bug triage

![Ranked bug triage queue](docs/screenshots/bug-triage.png)

Generate the round handout PDF from the current outputs and labelled holdout:

```bash
python scripts/generate_brief.py
# or: make brief
```

This writes `out/passionfruit_ops_brief.pdf` with the approach, measured metrics,
decision matrix, hurdles and responses, caveats, cost estimate, and a short demo talk track.

Generate a separate **private interview-preparation guide** (founder-style critique,
plain-language technical explanations, honest limitations, and a roadmap to stronger
validation). This is coaching material, not a submission artifact:

```bash
python scripts/generate_interview_prep.py
# or: make private-prep
```

The evaluation commands count missing labelled predictions as errors and report
labelled-sample coverage. Focused evaluator regression tests run as part of `make eval`.
`eval.check_outputs` independently verifies the required CSV
schemas, source-ID coverage, dates, taxonomies, distinct-client MRR, report counts, and
issue ranking. A passing integrity check proves structural consistency, not semantic
correctness. The visible practice-label split is small and has been used during iteration;
do not describe it as an untouched blind test or as evidence of hidden-set accuracy.

## Where things live

| Concern | File |
|---|---|
| Only place that calls a model (cache + cost log) | `src/llm.py` |
| Deadline phrase to date (IST, Hinglish "kal/parso") | `src/dates.py` |
| in_sow, duplicate validation, urgent, review flags | `src/t3/rules.py` |
| Distinct-client MRR, fix match, regression flag, ranking | `src/t4/rank.py` |
| Prompts | `prompts/*.md` |
| All thresholds and model names | `src/config.py` |

## Current policy boundaries

`N_A_TYPES`, closed-task statuses and urgency rules reflect the available labels, not
universal business policy. Review them when the taxonomy or client contracts change.
Urgency flags are a routing heuristic, not calibrated probabilities. `in_sow` means the
requested item appears in the SOW catalogue; the pipeline does not infer remaining
monthly capacity from `monthly_qty`. Date handling assumes the source timestamps can be
normalized to IST; confirm that contract for any production connector. Re-run
`scripts/profile_labels.sql` when adding representative adjudicated labels.

## Cost

Cache hits are free and unlogged, so a costed end-to-end run needs a clean cache and
one `LLM_RUN_ID` shared by all pipeline commands. The usage summary groups calls by
that ID; older log rows are unscoped and cannot establish one full-run total. The
current Gemini 3.5 Flash-Lite estimate uses published Standard paid-tier pricing
($0.30/M input; $2.50/M output, checked 2026-12-18). The actual account tier is not
known, and historical logs do not include thought-token usage, so the estimate may be
low and is not an invoice. Google's unpaid Gemini services
may use submitted content to improve products and may involve human review; do not send
sensitive, confidential, or personal data through unpaid service. Review the current
[model/pricing](https://aistudio.google.com/docs/models/gemini-3.5-flash-lite) and
[terms](https://aistudio.google.com/docs/terms) before processing real client data.
