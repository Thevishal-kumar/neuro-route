from typing import Any, Dict, List
from app.schemas.api_schemas import ConfidenceResult


class ConfidenceEvaluator:
    """Computes an explainable heuristic confidence score (not a calibrated probability)."""

    def evaluate(
        self,
        query: str,
        answer: str,
        retrieved_chunks: List[Dict[str, Any]],
        tool_outputs: List[Dict[str, Any]],
        verification_passed: bool = True,
        escalation_threshold: float = 75.0,
        force_low_confidence_demo: bool = False,
    ) -> ConfidenceResult:
        if force_low_confidence_demo:
            return ConfidenceResult(
                confidence_score=42.0,
                relevance_score=50.0,
                completeness_score=35.0,
                evidence_score=40.0,
                consistency_score=43.0,
                verification_status="FAILED",
                scoring_method="heuristic_weighted_signals",
                is_calibrated_probability=False,
                escalation_threshold=escalation_threshold,
                low_confidence_reasons=[
                    "Controlled low-confidence trigger active.",
                    "Completeness and evidence scores fell below escalation threshold.",
                ],
                explanation="Heuristic confidence=42.0/100 (below threshold); escalation recommended.",
            )

        q_words = set(query.lower().split())
        a_words = set(answer.lower().split())
        overlap = len(q_words & a_words) / max(1, len(q_words))

        relevance = min(100.0, round(60.0 + overlap * 40.0, 1))
        completeness = min(100.0, round(55.0 + min(45.0, len(answer.split()) * 0.9), 1))

        if retrieved_chunks:
            avg_hybrid = sum(c.get("hybrid_score", 0.02) for c in retrieved_chunks) / len(retrieved_chunks)
            evidence = min(100.0, round(70.0 + avg_hybrid * 800.0, 1))
        elif tool_outputs and all(t.get("success", False) for t in tool_outputs):
            evidence = 95.0
        else:
            evidence = 78.0

        consistency = 90.0 if verification_passed else 45.0

        overall = round(
            0.30 * relevance + 0.25 * completeness + 0.25 * evidence + 0.20 * consistency,
            1,
        )

        low_reasons: List[str] = []
        if relevance < 70.0:
            low_reasons.append(f"Low query-term relevance ({relevance}/100).")
        if completeness < 65.0:
            low_reasons.append(f"Response appears brief/incomplete ({completeness}/100).")
        if evidence < 70.0:
            low_reasons.append(f"Weak retrieval or tool evidence ({evidence}/100).")
        if not verification_passed:
            low_reasons.append("Independent verification checks flagged issues.")

        status = "PASSED" if verification_passed and overall >= escalation_threshold else "REVIEW_REQUIRED"
        explanation = (
            f"Heuristic confidence={overall}/100 (threshold={escalation_threshold}, "
            f"relevance={relevance}, completeness={completeness}, evidence={evidence}, consistency={consistency}). "
            f"Status={status}."
        )

        return ConfidenceResult(
            confidence_score=overall,
            relevance_score=relevance,
            completeness_score=completeness,
            evidence_score=evidence,
            consistency_score=consistency,
            verification_status=status,
            scoring_method="heuristic_weighted_signals",
            is_calibrated_probability=False,
            escalation_threshold=escalation_threshold,
            low_confidence_reasons=low_reasons,
            explanation=explanation,
        )
