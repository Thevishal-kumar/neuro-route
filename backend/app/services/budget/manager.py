from app.schemas.api_schemas import BudgetConfig, BudgetStatusSchema


class ComputationalBudgetManager:
    """Tracks and enforces computational budget constraints per execution."""

    def __init__(self, config: BudgetConfig) -> None:
        self.initial = config
        self.consumed_time_ms = 0.0
        self.consumed_model_calls = 0
        self.consumed_tokens = 0
        self.consumed_cost_usd = 0.0
        self.consumed_escalations = 0
        self.exhausted = False
        self.exhaustion_reason = ""

    def can_afford(self, est_tokens: int = 200, est_cost_usd: float = 0.001, is_model_call: bool = True) -> bool:
        if self.consumed_time_ms >= self.initial.max_time_ms:
            self._exhaust("Maximum execution time reached.")
            return False
        if is_model_call and self.consumed_model_calls >= self.initial.max_model_calls:
            self._exhaust("Maximum model calls reached.")
            return False
        if self.consumed_tokens + est_tokens > self.initial.max_tokens:
            self._exhaust("Maximum token budget would be exceeded.")
            return False
        if self.consumed_cost_usd + est_cost_usd > self.initial.max_cost_usd:
            self._exhaust("Maximum cost budget would be exceeded.")
            return False
        return True

    def can_escalate(self) -> bool:
        if self.consumed_escalations >= self.initial.max_escalations:
            self._exhaust("Maximum escalation attempts reached.")
            return False
        return self.can_afford(est_tokens=400, est_cost_usd=0.003, is_model_call=True)

    def record(
        self,
        time_ms: float = 0.0,
        model_calls: int = 0,
        tokens: int = 0,
        cost_usd: float = 0.0,
        escalations: int = 0,
    ) -> None:
        self.consumed_time_ms = round(self.consumed_time_ms + time_ms, 2)
        self.consumed_model_calls += model_calls
        self.consumed_tokens += tokens
        self.consumed_cost_usd = round(self.consumed_cost_usd + cost_usd, 6)
        self.consumed_escalations += escalations

    def _exhaust(self, reason: str) -> None:
        self.exhausted = True
        self.exhaustion_reason = reason

    def status(self) -> BudgetStatusSchema:
        return BudgetStatusSchema(
            initial=self.initial,
            consumed_time_ms=self.consumed_time_ms,
            consumed_model_calls=self.consumed_model_calls,
            consumed_tokens=self.consumed_tokens,
            consumed_cost_usd=self.consumed_cost_usd,
            consumed_escalations=self.consumed_escalations,
            remaining_time_ms=max(0.0, round(self.initial.max_time_ms - self.consumed_time_ms, 2)),
            remaining_model_calls=max(0, self.initial.max_model_calls - self.consumed_model_calls),
            remaining_tokens=max(0, self.initial.max_tokens - self.consumed_tokens),
            remaining_cost_usd=max(0.0, round(self.initial.max_cost_usd - self.consumed_cost_usd, 6)),
            exhausted=self.exhausted,
            exhaustion_reason=self.exhaustion_reason,
        )
