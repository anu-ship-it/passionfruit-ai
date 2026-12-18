"""Write a privacy-safe aggregate snapshot for hosted dashboard deployments."""
from datetime import datetime, timezone
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from eval.eval_t3_calls import evaluate as evaluate_calls
from scripts.generate_brief import load_facts
from src import config


def load_usage_summary() -> dict:
    usage_file = config.LOGS / "llm_usage.jsonl"
    rows = []
    if usage_file.exists():
        for line_number, line in enumerate(
            usage_file.read_text(encoding="utf-8").splitlines(), 1
        ):
            if not line.strip():
                continue
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError as error:
                raise ValueError(
                    f"Invalid usage log JSON at {usage_file}, line {line_number}: {error}"
                ) from error

    summary = {
        "calls": 0,
        "input": 0,
        "output": 0,
        "cost": 0.0,
        "by_model": {},
        "by_tag": {},
        "by_run": {},
        "latest_run_id": "",
        "unscoped_calls": 0,
        "unpriced": [],
        "missing_thoughts": 0,
    }
    unpriced = set()
    for row in rows:
        model = str(row.get("model", "unknown"))
        input_tokens = int(row.get("input_tokens", 0))
        output_tokens = int(row.get("output_tokens", 0))
        model_totals = summary["by_model"].setdefault(
            model, {"calls": 0, "input": 0, "output": 0, "cost": 0.0}
        )
        model_totals["calls"] += 1
        model_totals["input"] += input_tokens
        model_totals["output"] += output_tokens
        summary["calls"] += 1
        summary["input"] += input_tokens
        summary["output"] += output_tokens
        if model in config.PRICES:
            input_rate, output_rate = config.PRICES[model]
            row_cost = (
                input_tokens * input_rate + output_tokens * output_rate
            ) / 1_000_000
            model_totals["cost"] += row_cost
            summary["cost"] += row_cost
        else:
            unpriced.add(model)
            row_cost = 0.0
        if model.startswith("gemini") and "thinking_tokens" not in row:
            summary["missing_thoughts"] += 1

        tag = str(row.get("tag", "unknown") or "unknown")
        tag_totals = summary["by_tag"].setdefault(
            tag, {"calls": 0, "input": 0, "output": 0}
        )
        tag_totals["calls"] += 1
        tag_totals["input"] += input_tokens
        tag_totals["output"] += output_tokens

        run_id = str(row.get("run_id", "") or "")
        if not run_id:
            summary["unscoped_calls"] += 1
            continue
        run_totals = summary["by_run"].setdefault(
            run_id, {"calls": 0, "input": 0, "output": 0, "cost": 0.0, "latest": ""}
        )
        run_totals["calls"] += 1
        run_totals["input"] += input_tokens
        run_totals["output"] += output_tokens
        run_totals["cost"] += row_cost
        run_totals["latest"] = max(run_totals["latest"], str(row.get("ts", "")))

    summary["unpriced"] = sorted(unpriced)
    summary["latest_run_id"] = max(
        summary["by_run"],
        key=lambda run_id: summary["by_run"][run_id]["latest"],
        default="",
    )
    return summary


def main() -> None:
    facts = load_facts()
    t3_accuracy, t3_review = facts["t3_accuracy"]
    snapshot = {
        "format_version": 1,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "evaluation_scope": (
            "Visible practice-label holdout used during development; not a blind test."
        ),
        "current_review_count": int(facts["review"]),
        "t3_accuracy": t3_accuracy,
        "t3_review": t3_review,
        "t4_accuracy": facts["t4_accuracy"],
        "calls": evaluate_calls("holdout"),
        "usage": load_usage_summary(),
    }
    output = config.OUT / "dashboard_snapshot.json"
    output.write_text(
        json.dumps(snapshot, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"Wrote privacy-safe dashboard snapshot: {output}")


if __name__ == "__main__":
    main()
