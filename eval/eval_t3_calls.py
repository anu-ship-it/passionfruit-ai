"""Evaluate owner and date extraction for labelled call commitments.

Commitment wording is paraphrasable, so this evaluator deliberately reports text
coverage for human review rather than pretending exact-string match is semantic
accuracy. Usage: python -m eval.eval_t3_calls [tune|holdout|all]
"""
import json
import sys

import pandas as pd

from src import config, db


def _norm(value) -> str:
    text = "" if value is None else str(value).strip()
    return "" if text.lower() in {"nan", "none", "null", "nat"} else text


def evaluate(split: str = "holdout") -> dict:
    labels = db.load("train_labels", "t3_call_commitments").copy()
    labels["call_id"] = labels["call_id"].astype(str)
    labels["commitment_no"] = labels["commitment_no"].astype(str)
    if split != "all":
        split_ids = json.loads(
            (config.ROOT / "eval" / "split.json").read_text(encoding="utf-8")
        )["t3_calls"][split]
        labels = labels[labels["call_id"].isin(split_ids)]

    pred = pd.read_csv(config.OUT / "t3_commitments.csv", dtype=str, keep_default_na=False)
    keys = ["call_id", "commitment_no"]
    merged = labels.merge(pred, on=keys, how="left", suffixes=("_gold", "_pred"))
    matched = merged["commitment_pred"].notna()
    label_keys = set(zip(labels["call_id"], labels["commitment_no"]))
    pred_keys = set(zip(pred["call_id"], pred["commitment_no"]))
    metrics = {
        "labelled": len(merged),
        "aligned": int(matched.sum()),
        "missing": int((~matched).sum()),
        "outside_labelled_sample": len(pred_keys - label_keys),
    }

    for field in ("owner_side", "due_date"):
        gold = merged[f"{field}_gold"].map(_norm)
        got = merged[f"{field}_pred"].map(_norm)
        correct = matched & gold.eq(got)
        metrics[field] = float(correct.mean()) if len(merged) else 0.0

    text_present = matched & merged["commitment_pred"].fillna("").str.strip().ne("")
    metrics["text_coverage"] = int(text_present.sum())
    return metrics


def main(split: str = "holdout") -> None:
    metrics = evaluate(split)
    print(
        f"split={split}: {metrics['labelled']} labelled commitments, "
        f"{metrics['aligned']} aligned, {metrics['missing']} missing predictions, "
        f"{metrics['outside_labelled_sample']} predictions outside labelled sample"
    )
    print(f"  {'owner_side':<18} accuracy {metrics['owner_side']:.3f} (n={metrics['labelled']})")
    print(f"  {'due_date':<18} accuracy {metrics['due_date']:.3f} (n={metrics['labelled']})")
    print(f"  commitment text   coverage {metrics['text_coverage']}/{metrics['labelled']}")
    print("  wording quality   requires human semantic review; exact string equality is not used")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "holdout")
