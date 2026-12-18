"""Score out/t3_asks.csv against train_labels.t3_message_labels.

Default is the holdout split. Usage: python -m eval.eval_t3 [tune|holdout|all]

Besides per-field accuracy it checks the review flag: do flagged rows actually
contain more errors than unflagged ones? If not, the flag is decoration.
Rows are aligned on (msg_id, ask_no). Missing labelled predictions count as errors;
predictions outside the labelled sample are reported separately, not called false positives.
"""
import json
import sys

import pandas as pd

from src import config, db

FIELDS = {
    "ask_type": "ask_type",
    "in_sow": "in_sow",
    "due_date": "commitment_due",
    "duplicate_of_task": "duplicate_of_task",
    "urgent": "urgent",
}


def _norm(v) -> str:
    s = "" if v is None else str(v).strip()
    return "" if s.lower() in {"nan", "none", "null", "nat"} else s


def _cmp(field, g, p) -> bool:
    g, p = _norm(g), _norm(p)
    if field == "urgent":
        return (g.lower() in {"true", "t", "1", "yes"}) == (p.lower() in {"true", "t", "1", "yes"})
    if field == "due_date":
        return g[:10] == p[:10]
    return g.lower() == p.lower()


def score_predictions(labels: pd.DataFrame, predictions: pd.DataFrame) -> dict:
    keys = ["msg_id", "ask_no"]
    gold = labels.copy()
    pred = predictions.copy()
    for frame in (gold, pred):
        for key in keys:
            frame[key] = frame[key].astype(str)
    if gold.duplicated(keys).any():
        raise ValueError("Ground-truth labels contain duplicate (msg_id, ask_no) keys")
    duplicate_predictions = int(pred.duplicated(keys).sum())
    if duplicate_predictions:
        pred = pred.loc[~pred.duplicated(keys, keep=False)].copy()
    gold = gold.rename(columns={c: f"g_{c}" for c in gold.columns if c not in keys})
    pred = pred.rename(columns={c: f"p_{c}" for c in pred.columns if c not in keys})
    merged = gold.merge(pred, on=keys, how="left")
    matched = merged["p_ask_type"].notna()
    gold_keys = set(zip(gold["msg_id"], gold["ask_no"]))
    pred_keys = set(zip(pred["msg_id"], pred["ask_no"]))

    metrics = {}
    errors = pd.Series(False, index=merged.index)
    for field, gold_field in FIELDS.items():
        gold_col, pred_col = f"g_{gold_field}", f"p_{field}"
        if gold_col not in merged:
            continue
        correct = merged.apply(
            lambda row: bool(matched.loc[row.name])
            and _cmp(field, row[gold_col], row.get(pred_col, "")),
            axis=1,
        )
        metrics[field] = float(correct.mean()) if len(merged) else 0.0
        errors |= ~correct

    flagged = merged.get("p_reason", pd.Series("", index=merged.index)).fillna("").str.startswith(
        "NEEDS REVIEW"
    )
    return {
        "metrics": metrics,
        "errors": errors,
        "flagged": flagged,
        "labelled": len(merged),
        "aligned": int(matched.sum()),
        "missing": int((~matched).sum()),
        "outside_labelled_sample": len(pred_keys - gold_keys),
        "duplicate_predictions": duplicate_predictions,
        "confusions": merged[matched],
    }


def main(split: str = "holdout") -> None:
    lab = db.load("train_labels", "t3_message_labels")
    lab["msg_id"] = lab["msg_id"].astype(str)
    lab["ask_no"] = lab["ask_no"].astype(str)
    if split != "all":
        ids = set(json.loads((config.ROOT / "eval" / "split.json").read_text())["t3_messages"][split])
        lab = lab[lab["msg_id"].isin(ids)]
    pred = pd.read_csv(config.OUT / "t3_asks.csv", dtype=str, keep_default_na=False)

    result = score_predictions(lab, pred)
    print(f"split={split}: {result['labelled']} labelled asks, {result['aligned']} aligned, "
          f"{result['missing']} missing predictions, "
          f"{result['outside_labelled_sample']} predictions outside labelled sample, "
          f"{result['duplicate_predictions']} duplicate prediction keys")

    for field in FIELDS:
        if field in result["metrics"]:
            print(f"  {field:<18} accuracy {result['metrics'][field]:.3f} "
                  f"(n={result['labelled']})")
    flagged, errors = result["flagged"], result["errors"]
    print(f"review flag: {int(flagged.sum())}/{result['labelled']} labelled asks flagged")
    if flagged.any() and (~flagged).any():
        print(f"  error rate flagged {errors[flagged].mean():.3f} vs unflagged "
              f"{errors[~flagged].mean():.3f}; flags catch "
              f"{int(errors[flagged].sum())}/{int(errors.sum())} incorrect asks")
    print("worst ask_type confusions:")
    mm = result["confusions"]
    if "g_ask_type" in mm:
        bad = mm[mm["g_ask_type"].str.lower() != mm["p_ask_type"].fillna("").str.lower()]
        print(bad.groupby(["g_ask_type", "p_ask_type"]).size().sort_values(ascending=False).head(8).to_string())


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "holdout")
