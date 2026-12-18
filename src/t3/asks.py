"""Task 3 Part A: client messages -> asks.

The LLM reads each message and proposes asks. Code resolves dates, validates in_sow
and duplicate ids, derives urgent, and decides needs_review.

Run: python -m src.t3.asks
Writes out/t3_asks.csv (required columns only; review reasons are prefixed in `reason`)
and out/t3_asks_debug.csv (everything, for error analysis).
"""
from concurrent.futures import ThreadPoolExecutor

import pandas as pd

from .. import config, db, llm
from ..dates import REVIEW_NOTES, resolve, to_ist_date
from ..similarity import top_k
from . import rules

SYSTEM = (config.PROMPTS / "t3_asks.md").read_text(encoding="utf-8")
OUT_COLS = ["msg_id", "ask_no", "ask_type", "in_sow", "due_date",
            "duplicate_of_task", "urgent", "reason"]


def _user_prompt(msg, client_name, sow_items, cands) -> str:
    sow = "\n".join(f"- {i}" for i in sow_items) or "(none)"
    tasks = "\n".join(f"- {tid}: {txt}" for tid, txt in cands) or "(none)"
    return (
        f"Client: {client_name}\nChannel: {msg.channel}\nSender: {msg.sender}\n"
        f"Sent at: {msg.sent_at}\n\n"
        f"SOW items for this client (use these exact names):\n{sow}\n\n"
        f"Open tasks that might already cover this message:\n{tasks}\n\n"
        f'Message:\n"""\n{msg.text}\n"""'
    )


def _blank(msg, ask_no, flags):
    return {
        "msg_id": msg.msg_id, "ask_no": ask_no, "ask_type": "", "in_sow": "",
        "due_date": "", "duplicate_of_task": "", "urgent": "",
        "reason": f"NEEDS REVIEW [{', '.join(flags)}]",
        "client_id": msg.client_id, "flags": ";".join(flags), "needs_review": True,
        "confidence": "", "summary": "", "sow_item": "", "deadline_phrase": "",
        "deadline_tense": "", "urgency_signals": "", "dup_score": "",
    }


def process_message(msg, client_name, sow_items, open_tasks) -> list[dict]:
    task_text = dict(open_tasks)
    cands = top_k(msg.text, open_tasks, k=config.DUP_TOP_K)
    cand_scores = dict(cands)
    prompt = _user_prompt(msg, client_name, sow_items, [(t, task_text[t]) for t, _ in cands])
    try:
        result = llm.call_json(SYSTEM, prompt, model=config.MODEL_FAST,
                               max_tokens=1500, tag="t3_asks")
        asks = result.get("asks", [])
    except Exception as e:
        return [_blank(msg, 1, [f"llm_error:{type(e).__name__}"])]
    if not asks:
        return [_blank(msg, 1, ["no_asks_extracted"])]

    anchor = to_ist_date(msg.sent_at)
    rows = []
    for i, a in enumerate(asks, 1):
        flags = []
        atype = a.get("ask_type")
        if atype not in config.ASK_TYPES:
            flags.append("bad_ask_type")
            atype = ""
        due, note = resolve(a.get("deadline_phrase"), anchor, a.get("deadline_tense"))
        if note in REVIEW_NOTES:
            flags.append(f"date:{note}")
        in_sow, f = rules.sow_check(atype, a.get("sow_item"), sow_items)
        flags += f
        dup, f = rules.check_duplicate(a.get("duplicate_of_task"), cand_scores)
        flags += f
        urgent = rules.derive_urgent(a.get("urgency_signals"), due, anchor, atype, msg.text)
        try:
            conf = float(a.get("confidence"))
        except (TypeError, ValueError):
            conf = None
        if conf is None or conf < config.CONF_MIN:
            flags.append("low_confidence")

        prefix = f"NEEDS REVIEW [{', '.join(flags)}] " if flags else ""
        rows.append({
            "msg_id": msg.msg_id, "ask_no": i, "ask_type": atype, "in_sow": in_sow,
            "due_date": due.isoformat() if due else "",
            "duplicate_of_task": dup or "", "urgent": urgent,
            "reason": prefix + (a.get("reason") or ""),
            "client_id": msg.client_id, "flags": ";".join(flags),
            "needs_review": bool(flags), "confidence": conf,
            "summary": a.get("summary", ""), "sow_item": a.get("sow_item", ""),
            "deadline_phrase": a.get("deadline_phrase", ""),
            "deadline_tense": a.get("deadline_tense", ""),
            "urgency_signals": "|".join(a.get("urgency_signals") or []),
            "dup_score": cand_scores.get(dup, "") if dup else "",
        })
    return rows


def main_batch() -> None:
    msgs = db.load("t3_intake", "messages").sort_values("sent_at")
    clients = db.load("t3_intake", "clients")
    sow = db.load("t3_intake", "sow_items")
    tasks = db.load("t3_intake", "existing_tasks")
    names = dict(zip(clients["client_id"], clients["client_name"]))
    sow_by = sow.groupby("client_id")["item"].apply(list).to_dict()
    open_by = {cid: rules.open_tasks(tasks, cid) for cid in names}
    batch_system = SYSTEM + """

BATCH MODE:
Extract asks for every message below. Return JSON only:
{"rows":[{"msg_id":"...","ask_no":1,"ask_type":"...","summary":"...","sow_item":"...","deadline_phrase":"...","deadline_tense":null,"urgency_signals":[],"duplicate_of_task":null,"confidence":0.0,"reason":"..."}]}
Use the exact ask_type and SOW rules above. Split messages with multiple asks. Copy msg_id exactly.
"""
    all_rows = []
    msg_list = list(msgs.itertuples(index=False))
    for start in range(0, len(msg_list), 10):
        batch = msg_list[start:start + 10]
        blocks = []
        for msg in batch:
            sow_items = sow_by.get(msg.client_id, [])
            sow_text = "\n".join(f"- {i}" for i in sow_items) or "(none)"
            open_tasks = open_by.get(msg.client_id, [])
            task_text = dict(open_tasks)
            cands = top_k(msg.text, open_tasks, k=config.DUP_TOP_K)
            task_texts = "\n".join(f"- {tid}: {task_text[tid]}" for tid, _ in cands) or "(none)"
            blocks.append(
                f"[MESSAGE {msg.msg_id}] Client: {names.get(msg.client_id, str(msg.client_id))}\n"
                f"Channel: {msg.channel} | Sender: {msg.sender} | Sent at: {msg.sent_at}\n"
                f"SOW:\n{sow_text}\nOpen tasks:\n{task_texts}\nText:\n{msg.text}"
            )
        result = llm.call_json(
            batch_system,
            "\n\n".join(blocks),
            model=config.MODEL_FAST,
            max_tokens=8000,
            tag="t3_asks",
        )
        extracted = result.get("rows", []) if isinstance(result, dict) else []
        by_msg = {}
        for a in extracted:
            if str(a.get("msg_id")):
                by_msg.setdefault(str(a["msg_id"]), []).append(a)
        for msg in batch:
            asks = by_msg.get(str(msg.msg_id), [])
            if not asks:
                all_rows += [_blank(msg, 1, ["no_asks_extracted"])]
                continue
            anchor = to_ist_date(msg.sent_at)
            open_tasks = open_by.get(msg.client_id, [])
            cands = dict(top_k(msg.text, open_tasks, k=config.DUP_TOP_K))
            sow_items = sow_by.get(msg.client_id, [])
            for i, a in enumerate(asks, 1):
                flags = []
                atype = a.get("ask_type")
                if atype not in config.ASK_TYPES:
                    flags.append("bad_ask_type")
                    atype = ""
                due, note = resolve(a.get("deadline_phrase"), anchor, a.get("deadline_tense"))
                if note in REVIEW_NOTES:
                    flags.append(f"date:{note}")
                in_sow, f = rules.sow_check(atype, a.get("sow_item"), sow_items)
                flags += f
                dup, f = rules.check_duplicate(a.get("duplicate_of_task"), cands)
                flags += f
                urgent = rules.derive_urgent(a.get("urgency_signals"), due, anchor, atype, msg.text)
                try:
                    conf = float(a.get("confidence"))
                except (TypeError, ValueError):
                    conf = None
                if conf is None or conf < config.CONF_MIN:
                    flags.append("low_confidence")
                prefix = f"NEEDS REVIEW [{', '.join(flags)}] " if flags else ""
                all_rows.append({
                    "msg_id": msg.msg_id, "ask_no": i, "ask_type": atype,
                    "in_sow": in_sow, "due_date": due.isoformat() if due else "",
                    "duplicate_of_task": dup or "", "urgent": urgent,
                    "reason": prefix + (a.get("reason") or ""),
                    "client_id": msg.client_id, "flags": ";".join(flags),
                    "needs_review": bool(flags), "confidence": conf,
                    "summary": a.get("summary", ""), "sow_item": a.get("sow_item", ""),
                    "deadline_phrase": a.get("deadline_phrase", ""),
                    "deadline_tense": a.get("deadline_tense", ""),
                    "urgency_signals": "|".join(a.get("urgency_signals") or []),
                    "dup_score": cands.get(dup, "") if dup else "",
                })
        print(f"processed {min(start + 10, len(msg_list))}/{len(msg_list)} messages")
    df = pd.DataFrame(all_rows)
    config.OUT.mkdir(exist_ok=True)
    df[OUT_COLS].to_csv(config.OUT / "t3_asks.csv", index=False)
    df.to_csv(config.OUT / "t3_asks_debug.csv", index=False)
    print(f"{len(msg_list)} messages -> {len(df)} asks; "
          f"{int(df['needs_review'].sum())} flagged for review")


def main() -> None:
    msgs = db.load("t3_intake", "messages").sort_values("sent_at")
    clients = db.load("t3_intake", "clients")
    sow = db.load("t3_intake", "sow_items")
    tasks = db.load("t3_intake", "existing_tasks")
    names = dict(zip(clients["client_id"], clients["client_name"]))
    sow_by = sow.groupby("client_id")["item"].apply(list).to_dict()

    def work(msg):
        return process_message(msg, names.get(msg.client_id, str(msg.client_id)),
                               sow_by.get(msg.client_id, []),
                               rules.open_tasks(tasks, msg.client_id))

    with ThreadPoolExecutor(config.WORKERS) as ex:
        results = list(ex.map(work, msgs.itertuples(index=False)))
    df = pd.DataFrame([r for rs in results for r in rs])
    config.OUT.mkdir(exist_ok=True)
    df[OUT_COLS].to_csv(config.OUT / "t3_asks.csv", index=False)
    df.to_csv(config.OUT / "t3_asks_debug.csv", index=False)
    print(f"{len(msgs)} messages -> {len(df)} asks; "
          f"{int(df['needs_review'].sum())} flagged for review")


if __name__ == "__main__":
    main_batch()
