from typing import List, Tuple
from app.core.config import get_settings
from app.schemas.api_schemas import ConfidenceResult, ConfidenceThresholds, EscalationEventSchema
from app.services.budget.manager import ComputationalBudgetManager


class EscalationController:
    """Decides whether to accept, verify, escalate, or terminate based on confidence and budget."""

    def __init__(self, thresholds: ConfidenceThresholds) -> None:
        self.thresholds = thresholds
        self.history: List[EscalationEventSchema] = []

    def should_escalate(
        self,
        confidence: ConfidenceResult,
        budget: ComputationalBudgetManager,
        current_model: str,
    ) -> Tuple[bool, str, str]:
        """Returns (should_escalate, action, termination_reason)."""
        if confidence.confidence_score >= self.thresholds.accept_threshold:
            return False, "accept", "confidence_accepted"

        if not budget.can_escalate():
            return False, "terminate", f"budget_exhausted: {budget.exhaustion_reason}"

        if current_model != get_settings().groq_advanced_model:
            return True, "escalate_to_advanced_model", ""
        return False, "terminate", "max_capability_reached"

    def record_escalation(
        self,
        reason: str,
        action_taken: str,
        previous_confidence: float,
        updated_confidence: float,
    ) -> None:
        self.history.append(
            EscalationEventSchema(
                step_number=len(self.history) + 1,
                reason=reason,
                action_taken=action_taken,
                previous_confidence=previous_confidence,
                updated_confidence=updated_confidence,
                improved=updated_confidence > previous_confidence,
            )
        )
