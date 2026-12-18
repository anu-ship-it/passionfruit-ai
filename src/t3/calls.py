"""Task 3 Part B: call transcripts -> commitments.

The LLM lists promises with a verbatim evidence quote and the raw deadline phrase.
Code verifies the quote really appears in the transcript and resolves the date
against call_date. Run: python -m src.t3.calls
"""
import re
from concurrent.futures import ThreadPoolExecutor

import pandas as pd

from .. import config, db, llm
from ..dates import REVIEW_NOTES, resolve, to_ist_date

SYSTEM = (config.PROMPTS / "t3_calls.md").read_text(encoding="utf-8")
OUT_COLS = ["call_id", "commitment_no", "owner_side", "commitment", "due_date"]


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s]", "", str(s).lower())).strip()


def process_call(call, client_name) -> list[dict]:
    prompt = (f"Client: {client_name}\nCall date: {call.call_date}\n\n"
              f'Transcript:\n"""\n{call.transcript}\n"""')
    try:
        result = llm.call_json(SYSTEM, prompt, model=config.MODEL_CALLS,
                               max_tokens=4000, tag="t3_calls")
        items = result.get("commitments", [])
    except Exception as e:
        return [{"call_id": call.call_id, "commitment_no": 1, "owner_side": "",
                 "commitment": "", "due_date": "", "flags": f"llm_error:{type(e).__name__}"}]

    anchor = to_ist_date(call.call_date)
    transcript_n = _norm(call.transcript)
    rows = []
    for i, c in enumerate(items, 1):
        flags = []
        side = str(c.get("owner_side", "")).lower()
        if side not in {"agency", "client"}:
            flags.append("bad_owner_side")
        quote = _norm(c.get("evidence_quote", ""))
        if not quote or quote not in transcript_n:
            flags.append("quote_not_in_transcript")
        due, note = resolve(c.get("deadline_phrase"), anchor, c.get("deadline_tense"))
        if note in REVIEW_NOTES:
            flags.append(f"date:{note}")
        try:
            if float(c.get("confidence")) < config.CONF_MIN:
                flags.append("low_confidence")
        except (TypeError, ValueError):
            flags.append("low_confidence")
        rows.append({
            "call_id": call.call_id, "commitment_no": i, "owner_side": side,
            "commitment": c.get("commitment", ""),
            "due_date": due.isoformat() if due else "",
            "flags": ";".join(flags), "evidence_quote": c.get("evidence_quote", ""),
            "deadline_phrase": c.get("deadline_phrase", ""),
            "confidence": c.get("confidence", ""),
        })
    return rows


def main() -> None:
    calls = db.load("t3_intake", "call_transcripts")
    clients = db.load("t3_intake", "clients")
    names = dict(zip(clients["client_id"], clients["client_name"]))
    with ThreadPoolExecutor(min(config.WORKERS, 4)) as ex:
        results = list(ex.map(
            lambda c: process_call(c, names.get(c.client_id, str(c.client_id))),
            calls.itertuples(index=False)))
    df = pd.DataFrame([r for rs in results for r in rs])
    config.OUT.mkdir(exist_ok=True)
    df[OUT_COLS].to_csv(config.OUT / "t3_commitments.csv", index=False)
    df.to_csv(config.OUT / "t3_commitments_debug.csv", index=False)
    print(f"{len(calls)} calls -> {len(df)} commitments; "
          f"{int((df['flags'] != '').sum())} flagged")


if __name__ == "__main__":
    main()
