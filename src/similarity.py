"""Cheap lexical similarity. Character n-grams tolerate typos and Hinglish spellings.

Used to shortlist duplicate-task candidates so the LLM never sees (or invents) ids
outside a small, code-chosen set.
"""
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity


def top_k(query: str, candidates: list[tuple[str, str]], k: int = 5) -> list[tuple[str, float]]:
    """candidates: [(id, text)]. Returns [(id, cosine_score)] best first."""
    if not candidates:
        return []
    ids, texts = zip(*candidates)
    vec = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), lowercase=True)
    X = vec.fit_transform(list(texts) + [query])
    sims = cosine_similarity(X[-1], X[:-1]).ravel()
    order = sims.argsort()[::-1][:k]
    return [(ids[i], float(sims[i])) for i in order]
