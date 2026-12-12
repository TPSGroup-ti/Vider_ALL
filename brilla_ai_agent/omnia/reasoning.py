from __future__ import annotations

from typing import Any


class GeneralReasoner:
    """Evidence-grounded reasoning scaffold; it does not claim unverified facts."""

    def analyze(self, question: str, *, evidence: list[dict[str, Any]] | None = None,
                constraints: list[str] | None = None) -> dict[str, Any]:
        question = question.strip() if isinstance(question, str) else ""
        if not question or len(question) > 12000:
            raise ValueError("Question must be 1 to 12000 characters")
        evidence = evidence or []
        if len(evidence) > 100:
            raise ValueError("At most 100 evidence items are allowed")
        normalized = []
        for item in evidence:
            if not isinstance(item, dict):
                raise ValueError("Evidence items must be objects")
            source = str(item.get("source", "")).strip()
            text = str(item.get("text", "")).strip()
            if not source or not text:
                raise ValueError("Each evidence item requires source and text")
            normalized.append({"source": source[:200], "text": text[:4000]})
        refs = list(dict.fromkeys(item["source"] for item in normalized))
        hypotheses = [
            {"statement": item["text"], "basis": item["source"], "status": "unverified"}
            for item in normalized
        ]
        unknowns = ["The root cause or conclusion is not established by evidence alone."]
        if not normalized:
            unknowns.append("No source evidence was supplied.")
        return {
            "question": question,
            "evidence_refs": refs,
            "observations": normalized,
            "hypotheses": hypotheses,
            "unknowns": unknowns,
            "constraints": [str(x)[:500] for x in (constraints or [])[:30]],
            "conclusion": "insufficient_evidence",
            "confidence": 0.0,
        }
