"""Score out/t4_reports.csv against train_labels.t4_report_labels.

Issue ids differ between prediction and labels, so grouping is scored pairwise: a pair
of labelled reports is 'together' if they share an issue. Reports a label places in
several issues are handled by set overlap. Usage: python -m eval.eval_t4 [tune|holdout|all]
"""
import itertools
import json
import sys

import pandas as pd

from src import config, db


def _members(df) -> dict[str, set]:
    return {r: set(g["issue_id"].astype(str)) for r, g in df.groupby("report_id")}


def main(split: str = "holdout") -> None:
    lab = db.load("train_labels", "t4_report_labels")
    lab["report_id"] = lab["report_id"].astype(str)
    pred = pd.read_csv(config.OUT / "t4_reports.csv", dtype=str, keep_default_na=False)
    if split != "all":
        ids = set(json.loads((config.ROOT / "eval" / "split.json").read_text())["t4_reports"][split])
        lab = lab[lab["report_id"].isin(ids)]
    gold, pm = _members(lab), _members(pred)
    ids = sorted(gold)
    missing = sorted(set(gold) - set(pm))
    unlabelled_predictions = sorted(set(pm) - set(gold))

    tp = fp = fn = 0
    for a, b in itertools.combinations(ids, 2):
        g = bool(gold[a] & gold[b])
        predicted_a, predicted_b = pm.get(a, set()), pm.get(b, set())
        p = bool(predicted_a & predicted_b) and "UNASSIGNED" not in predicted_a | predicted_b
        tp += g and p
        fp += (not g) and p
        fn += g and (not p)
    prec = tp / (tp + fp) if tp + fp else 0.0
    rec = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * prec * rec / (prec + rec) if prec + rec else 0.0
    print(f"split={split}: {len(ids)} labelled reports, {len(ids) - len(missing)} aligned, "
          f"{len(missing)} missing predictions, {len(unlabelled_predictions)} predictions "
          f"outside labelled sample | pairwise precision {prec:.3f} recall {rec:.3f} F1 {f1:.3f} "
          f"(TP={tp}, FP={fp}, FN={fn})")

    if "issue_type" in lab:
        gt = lab.groupby("report_id")["issue_type"].agg(lambda s: set(s.astype(str)))
        pt = pred.groupby("report_id")["issue_type"].agg(lambda s: set(s.astype(str)))
        eligible = [r for r in ids if len(gt[r]) == 1]
        if eligible:
            correct = sum(
                len(pt.get(r, set())) == 1 and gt[r] == pt[r]
                for r in eligible
            )
            print(f"issue_type accuracy (all single-issue labelled reports, "
                  f"n={len(eligible)}): {correct / len(eligible):.3f}")
    print(f"unassigned reports: {pred.loc[pred['issue_id'] == 'UNASSIGNED', 'report_id'].nunique()}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "holdout")
