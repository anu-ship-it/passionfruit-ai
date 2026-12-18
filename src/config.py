"""Central knobs. Change values here, not inside the pipeline code."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
CACHE = ROOT / "cache"
LOGS = ROOT / "logs"
OUT = ROOT / "out"
PROMPTS = ROOT / "prompts"

# --- Models ---------------------------------------------------------------
# Gemini model ids. Confirm availability against the provider's live model list.
MODEL_FAST = "gemini-3.5-flash-lite"       # batched message/call extraction
MODEL_STRONG = "gemini-3.5-flash-lite"     # few-call, high-stakes steps
MODEL_CALLS = MODEL_STRONG                # Task 3 Part B: only 8 transcripts
MODEL_T4 = MODEL_STRONG                   # Task 4: one grouping call over all reports
WORKERS = 3                               # bound concurrent model requests

# USD per 1M tokens (input, output). Gemini Standard paid-tier pricing verified
# 2026-12-18 at https://aistudio.google.com/docs/models/gemini-3.5-flash-lite.
# Other model rates are estimates and must be verified before use.
PRICES = {
    "gemini-3.5-flash-lite": (0.30, 2.50),
    "openai/gpt-oss-20b": (0.10, 0.10),
    "llama-3.1-8b-instant": (0.05, 0.08),
    "llama-3.3-70b-versatile": (0.59, 0.79),
}

# --- Thresholds (tune on the tune split, report on holdout) -----------------
CONF_MIN = 0.7           # below this model confidence -> needs review
DUP_TOP_K = 5            # open tasks shown to the model as duplicate candidates
DUP_MIN_SCORE = 0.25     # TF-IDF cosine below this -> a claimed duplicate is flagged
CLIENT_MATCH_MIN = 90    # rapidfuzz score for fuzzy client-name match (Task 4)

# --- Task 3 taxonomy --------------------------------------------------------
ASK_TYPES = {
    "report_request", "performance_question", "approval_given", "status_question",
    "broken_link_bug", "content_quality_complaint", "new_work_request", "scheduling",
    "access_tracking", "billing", "cancel_pause", "fyi_thanks", "client_instruction",
    "content_change_request", "task_relevance_complaint", "renewal_commercial",
    "delivery_request", "service_complaint",
}
# DERIVE FROM LABELS (profile step): ask types whose in_sow is always "n/a".
N_A_TYPES = {
    "approval_given", "billing", "broken_link_bug", "cancel_pause",
    "client_instruction", "content_quality_complaint", "fyi_thanks",
    "performance_question", "renewal_commercial", "scheduling",
    "service_complaint", "status_question", "task_relevance_complaint",
    "access_tracking",
}
# CONFIRM FROM DATA: which existing_tasks.status values mean "not open".
CLOSED_STATUSES = {"done", "closed", "completed", "cancelled", "canceled", "resolved"}

# --- Task 4 taxonomy --------------------------------------------------------
ISSUE_TYPES = {"bug", "feature_request", "quality_miss", "training_gap", "ops_alert"}
