"""Task 4: find which clients a report mentions. Code only, no LLM.

Client names live inside the report text. Exact name match first, then a unique
distinctive first word, then fuzzy match. Anything fuzzy or missing is flagged:
an unmatched report gets no MRR credit rather than a guessed client.
"""
import re

from rapidfuzz import fuzz

from .. import config


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]+", " ", str(s).lower())).strip()


def match_clients(text: str, clients, min_score: int = config.CLIENT_MATCH_MIN):
    """Returns (client_ids, flags) for one report."""
    t = _norm(text)
    names = {cid: _norm(n) for cid, n in zip(clients["client_id"], clients["client_name"])}
    first_counts = {}
    for n in names.values():
        w = n.split()[0] if n else ""
        first_counts[w] = first_counts.get(w, 0) + 1

    hits, flags = [], []
    for cid, n in names.items():
        if not n:
            continue
        if re.search(rf"\b{re.escape(n)}\b", t):
            hits.append(cid)
            continue
        first = n.split()[0]
        if len(first) >= 4 and first_counts[first] == 1 and re.search(rf"\b{re.escape(first)}\b", t):
            hits.append(cid)
            flags.append("partial_name_match")
            continue
        if len(n) >= 5 and fuzz.partial_ratio(n, t) >= min_score:
            hits.append(cid)
            flags.append("fuzzy_client_match")
    if not hits:
        flags.append("no_client_found")
    return hits, sorted(set(flags))
