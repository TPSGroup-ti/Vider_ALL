from __future__ import annotations

import re


def evaluate_candidates(prompt: str, candidates: list[dict]) -> list[dict]:
    """Rank candidate outputs using transparent heuristics, not a claim of factual truth."""
    if not candidates:
        raise ValueError("At least one candidate is required")
    prompt_terms = {word.lower() for word in re.findall(r"[\w-]{3,}", prompt)}
    ranked = []
    for candidate in candidates:
        answer = str(candidate.get("answer", "")).strip()
        if not answer:
            raise ValueError("Each candidate must include a non-empty answer")
        words = re.findall(r"[\w-]+", answer)
        answer_terms = {word.lower() for word in words}
        relevance = len(prompt_terms & answer_terms) / max(1, len(prompt_terms))
        length_signal = min(len(words) / 180.0, 1.0)
        evidence_signal = 1.0 if re.search(r"https?://|\bdoi:", answer, re.I) else 0.0
        structure_signal = 1.0 if re.search(r"(^|\n)\s*(?:[-*]|\d+[.)])\s+", answer) else 0.0
        score = round(0.40 * relevance + 0.25 * length_signal +
                      0.25 * evidence_signal + 0.10 * structure_signal, 6)
        ranked.append({
            "provider": str(candidate.get("provider", "unknown")),
            "answer": answer, "score": score,
            "signals": {"prompt_term_coverage": round(relevance, 4),
                        "detail": round(length_signal, 4),
                        "links_or_doi_present": evidence_signal,
                        "structured_format": structure_signal}
        })
    ranked.sort(key=lambda item: item["score"], reverse=True)
    for index, item in enumerate(ranked, start=1):
        item["rank"] = index
        item["evaluation_note"] = "Heuristic ranking only; this score does not establish factual correctness."
    return ranked
