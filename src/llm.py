"""The only file that talks to an LLM provider.

- Returns parsed JSON (JSON mode; every prompt asks for a top-level object).
- Caches every response on disk by hash(model, system, user): reruns while tuning are free.
- Logs provider-reported token counts and an estimated cost for every real call.
  Set LLM_RUN_ID once before the pipeline commands to group a complete run across
  their separate processes. Cache hits are not logged; use a clean cache to cost a run.
- Retries honour the server's retry-after header: Groq rate limits (429) are the main
  failure mode on free/dev tiers, not bad JSON.

Usage summary: python -m src.llm
"""
import hashlib
import json
import os
import re
import threading
import time
import uuid
from datetime import datetime, timezone

from dotenv import load_dotenv

from . import config

load_dotenv(config.ROOT / ".env")

_client = None
_lock = threading.Lock()
MAX_ATTEMPTS = 6
RUN_ID = os.environ.get("LLM_RUN_ID") or f"standalone-{uuid.uuid4().hex[:12]}"


def _get_client():
    global _client
    if _client is None:
        from groq import Groq

        _client = Groq(max_retries=0, timeout=30)  # reads GROQ_API_KEY; we do our own backoff below
    return _client


def _get_gemini_client():
    global _client
    if _client is None:
        from google import genai
        _client = genai.Client(api_key=os.environ.get("GEMINI_API_KEY"))
    return _client


def _extract_json(text: str):
    text = text.strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        m = re.search(r"(\{.*\}|\[.*\])", text, re.S)
        if not m:
            raise
        return json.loads(m.group(1))


def _cost(model: str, tin: int, tout: int) -> float:
    if model not in config.PRICES:
        raise KeyError(f"No token pricing configured for model {model!r}")
    pin, pout = config.PRICES[model]
    return (tin * pin + tout * pout) / 1_000_000


def _log(model, tag, usage) -> None:
    prompt_tokens = getattr(usage, "prompt_tokens", 0) or 0
    tool_prompt_tokens = getattr(usage, "tool_prompt_tokens", 0) or 0
    candidate_tokens = getattr(usage, "completion_tokens", 0) or 0
    thinking_tokens = getattr(usage, "thinking_tokens", 0) or 0
    tin = prompt_tokens + tool_prompt_tokens
    tout = candidate_tokens + thinking_tokens
    row = {
        "ts": datetime.now(timezone.utc).isoformat(),
        "run_id": RUN_ID,
        "model": model,
        "tag": tag,
        "input_tokens": tin,
        "output_tokens": tout,
        "tool_prompt_tokens": tool_prompt_tokens,
        "thinking_tokens": thinking_tokens,
        "cost_usd": round(_cost(model, tin, tout), 6),
    }
    config.LOGS.mkdir(exist_ok=True)
    with _lock, open(config.LOGS / "llm_usage.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps(row) + "\n")


def _retry_wait(err, attempt: int) -> float:
    wait = 2 ** attempt
    headers = getattr(getattr(err, "response", None), "headers", None)
    if headers:
        try:
            wait = max(wait, float(headers.get("retry-after", 0)))
        except (TypeError, ValueError):
            pass
    return min(wait, 60)


def call_json(system: str, user: str, *, model: str | None = None,
              max_tokens: int = 2000, tag: str = ""):
    model = model or config.MODEL_FAST
    _cost(model, 0, 0)
    key = hashlib.sha256(
        json.dumps([model, system, user, max_tokens], ensure_ascii=False).encode()
    ).hexdigest()
    config.CACHE.mkdir(exist_ok=True)
    path = config.CACHE / f"{key}.json"
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))["result"]

    last_err = None
    for attempt in range(MAX_ATTEMPTS):
        try:
            if model.startswith("gemini"):
                from google.genai import types
                resp = _get_gemini_client().models.generate_content(
                    model=model,
                    contents=user,
                    config=types.GenerateContentConfig(
                        system_instruction=system,
                        temperature=0,
                        max_output_tokens=max_tokens,
                        response_mime_type="application/json",
                    ),
                )
                usage = getattr(resp, "usage_metadata", None)
                if usage is not None:
                    _log(model, tag, type("Usage", (), {
                        "prompt_tokens": getattr(usage, "prompt_token_count", 0),
                        "tool_prompt_tokens": getattr(usage, "tool_use_prompt_token_count", 0),
                        "completion_tokens": getattr(usage, "candidates_token_count", 0),
                        "thinking_tokens": getattr(usage, "thoughts_token_count", 0),
                    })())
                result = _extract_json(resp.text or "")
            else:
                resp = _get_client().chat.completions.create(
                    model=model,
                    messages=[{"role": "system", "content": system},
                              {"role": "user", "content": user}],
                    temperature=0,
                    max_tokens=max_tokens,
                    response_format={"type": "json_object"},
                )
                _log(model, tag, resp.usage)
                result = _extract_json(resp.choices[0].message.content or "")
            path.write_text(json.dumps({"result": result}, ensure_ascii=False),
                            encoding="utf-8")
            return result
        except Exception as e:  # 429 rate limit, network, malformed JSON
            last_err = e
            time.sleep(_retry_wait(e, attempt))
    raise RuntimeError(f"LLM call failed after {MAX_ATTEMPTS} attempts ({tag}): {last_err}")


def usage_summary() -> None:
    p = config.LOGS / "llm_usage.jsonl"
    if not p.exists():
        print("no usage logged yet")
        return
    rows = [json.loads(line) for line in p.read_text(encoding="utf-8").splitlines() if line]
    by = {}
    by_run = {}
    for r in rows:
        t = by.setdefault((r["tag"], r["model"]), [0, 0, 0, 0.0])
        t[0] += 1
        t[1] += r["input_tokens"]
        t[2] += r["output_tokens"]
        cost = _cost(r["model"], int(r["input_tokens"]), int(r["output_tokens"]))
        t[3] += cost
        run = by_run.setdefault(r.get("run_id") or "legacy-unscoped", [0, 0.0])
        run[0] += 1
        run[1] += cost
    print(f"{'tag':<14}{'model':<26}{'calls':>6}{'in_tok':>10}{'out_tok':>10}{'usd':>9}")
    for (tag, model), (n, i, o, c) in sorted(by.items()):
        print(f"{tag:<14}{model:<26}{n:>6}{i:>10}{o:>10}{c:>9.4f}")
    print("By run:")
    for run_id, (calls, cost) in sorted(by_run.items()):
        print(f"  {run_id}: {calls} calls, estimated ${cost:.4f}")
    print(f"ALL LOGS: {len(rows)} calls, estimated ${sum(values[3] for values in by.values()):.4f}")
    print("Totals use configured rates, are not invoices, and historical records may omit thought-token usage.")


if __name__ == "__main__":
    usage_summary()
