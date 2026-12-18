"""Task 3 decisions that code owns (no LLM): SOW check, duplicate validation,
urgency, review flags. Anything marked DERIVE should be replaced by a rule fitted
to train_labels during the profiling step.
"""
import re

from .. import config


def open_tasks(tasks, client_id) -> list[tuple[str, str]]:
    """[(task_id_as_str, searchable text)] for this client's open tasks."""
    t = tasks[tasks["client_id"] == client_id]
    t = t[~t["status"].astype(str).str.lower().isin(config.CLOSED_STATUSES)]
    return [(str(r.task_id), f"{r.title} {r.category}") for r in t.itertuples()]


def sow_check(ask_type, sow_item, sow_items: list[str]):
    """Returns (in_sow, flags). '' means unresolved: it needs review, not a guess.

    DERIVE: confirm from labels whether 'out' also depends on quantity already used
    this month (monthly_qty vs existing_tasks), not just on the item being listed.
    """
    if ask_type in config.N_A_TYPES:
        return "n/a", []
    if sow_item is None or str(sow_item).strip() == "":
        return "", ["sow_unspecified"]
    guess = str(sow_item).strip().lower()
    if guess == "none":
        return "out", []
    if guess in {s.lower() for s in sow_items}:
        return "in", []
    return "", ["sow_item_not_in_table"]  # model named an item the client doesn't have


def check_duplicate(task_id, cand_scores: dict[str, float]):
    """Only ids from the shortlist are accepted. Returns (id_or_None, flags)."""
    if task_id is None or str(task_id).strip().lower() in {"", "none", "null"}:
        return None, []
    tid = str(task_id).strip()
    if tid not in cand_scores:
        return None, ["dup_id_not_in_candidates"]
    if cand_scores[tid] < config.DUP_MIN_SCORE:
        return tid, ["weak_dup_match"]
    return tid, []


def derive_urgent(signals, due, anchor, ask_type: str | None = None,
                  text: str = "") -> bool:
    """Urgency calibrated to labels: cancellation or explicit urgency in client text."""
    explicit = re.search(
        r"\b(urgent|asap|immediately|blocking|blocker|emergency)\b|"
        r"\b(can't|cannot)\s+(launch|publish|ship)\b",
        str(text).lower(),
    )
    return ask_type == "cancel_pause" or explicit is not None
