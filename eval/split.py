"""Fixed, deterministic tune/holdout split of the labelled ids -> eval/split.json.

Tune prompts and thresholds on `tune` only; report numbers on `holdout`. Because the
split is a hash of the id, it never changes between runs or machines.
Run: python -m eval.split
"""
import hashlib
import json

from src import config, db

HOLDOUT_PCT = 40
SOURCES = {
    "t3_messages": ("t3_message_labels", "msg_id"),
    "t3_calls": ("t3_call_commitments", "call_id"),
    "t4_reports": ("t4_report_labels", "report_id"),
}


def bucket(key) -> str:
    h = int(hashlib.md5(str(key).encode()).hexdigest(), 16) % 100
    return "holdout" if h < HOLDOUT_PCT else "tune"


def main() -> None:
    out = {}
    for name, (table, col) in SOURCES.items():
        ids = sorted({str(i) for i in db.load("train_labels", table)[col]})
        out[name] = {"tune": [i for i in ids if bucket(i) == "tune"],
                     "holdout": [i for i in ids if bucket(i) == "holdout"]}
        print(name, {k: len(v) for k, v in out[name].items()})
    (config.ROOT / "eval" / "split.json").write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
