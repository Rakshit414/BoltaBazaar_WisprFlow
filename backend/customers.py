"""Customer name normalization and fuzzy candidate matching helpers."""

from __future__ import annotations

from difflib import SequenceMatcher
from typing import Any, Iterable, Mapping

from utils import normalize_customer_name


def match_customer_candidates(
    spoken_name: str,
    customers: Iterable[Mapping[str, Any]],
    threshold: float = 0.72,
) -> list[dict[str, Any]]:
    """Return matching customer records ordered by best normalized similarity."""
    query = normalize_customer_name(spoken_name)
    if not query:
        return []

    matches: list[tuple[float, dict[str, Any]]] = []
    for customer in customers:
        candidates = [customer.get("normalized_name") or normalize_customer_name(customer.get("name", ""))]
        for alias in customer.get("aliases") or []:
            candidates.append(normalize_customer_name(alias))

        best_score = 0.0
        for candidate in candidates:
            if not candidate:
                continue
            if candidate == query:
                best_score = 1.0
                break
            # Support last-name or token-level match (e.g. "sharma" -> "ramesh sharma")
            candidate_tokens = candidate.split()
            if query in candidate_tokens:
                best_score = max(best_score, 0.9)
            else:
                ratio = SequenceMatcher(None, query, candidate).ratio()
                best_score = max(best_score, ratio)

        if best_score >= threshold:
            matches.append((best_score, dict(customer)))

    matches.sort(key=lambda item: item[0], reverse=True)
    return [item[1] for item in matches]
