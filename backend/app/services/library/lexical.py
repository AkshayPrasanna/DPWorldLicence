"""Keyword search (BM25) over the saved licences.

Embeddings are good at meaning ("who can drive a lorry?") and poor at exact strings (a licence
number, a class code). BM25 is the opposite, so retrieval uses both and fuses the rankings.
Pure Python: the library is a few hundred short texts, not a web index.
"""

import math
import re
from collections import Counter
from itertools import pairwise

_TOKEN = re.compile(r"[a-z0-9]+")
# Words that appear in nearly every question and every licence, and so only add noise.
_STOP = frozenset(
    {
        *("a", "an", "and", "are", "as", "at", "be", "been", "by", "do", "does", "for", "from"),
        *("has", "have", "how", "i", "in", "is", "it", "its", "me", "my", "of", "on", "or"),
        *("that", "the", "their", "them", "there", "these", "this", "those", "to", "was"),
        *("were", "what", "when", "where", "which", "who", "whom", "whose", "will", "with"),
        *("any", "all", "licence", "licences", "license", "licenses", "driving", "driver"),
        "holder",
    }
)
_K1, _B = 1.5, 0.75


def tokens(text: str) -> list[str]:
    return [t for t in _TOKEN.findall(text.lower()) if t not in _STOP]


def document_tokens(text: str, licence_number: str | None) -> list[str]:
    """Tokens of a licence's text, plus its number with spacing removed, so that "MH12 2019..."
    can be found whether or not the question spaces it the same way."""
    extra = [re.sub(r"[^a-z0-9]", "", licence_number.lower())] if licence_number else []
    return tokens(text) + [t for t in extra if t]


def query_tokens(question: str) -> list[str]:
    found = tokens(question)
    # "MH12 20190001234" typed with a space should also match the unspaced number.
    squashed = [a + b for a, b in pairwise(found)]
    return found + squashed


def scores(query: list[str], documents: list[list[str]]) -> list[float]:
    """BM25 score of each document for the query (0.0 when nothing in common)."""
    if not documents:
        return []
    n = len(documents)
    average = (sum(len(d) for d in documents) / n) or 1.0
    frequency = Counter(t for d in documents for t in set(d))
    out: list[float] = []
    for doc in documents:
        counts = Counter(doc)
        total = 0.0
        for term in set(query):
            tf = counts.get(term, 0)
            if not tf:
                continue
            idf = math.log(1 + (n - frequency[term] + 0.5) / (frequency[term] + 0.5))
            total += idf * tf * (_K1 + 1) / (tf + _K1 * (1 - _B + _B * len(doc) / average))
        out.append(total)
    return out
