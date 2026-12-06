import asyncio
import random
import time
from datetime import datetime, timezone
from typing import Any, Awaitable, Callable, Dict, Optional, TypeVar

T = TypeVar("T")


class CircuitBreaker:
    """Simple per-service circuit breaker to avoid hammering repeatedly failing dependencies."""

    def __init__(self, failure_threshold: int = 3, reset_timeout_s: float = 30.0) -> None:
        self.failure_threshold = failure_threshold
        self.reset_timeout_s = reset_timeout_s
        self.failures: Dict[str, int] = {}
        self.opened_at: Dict[str, float] = {}

    def is_open(self, service: str) -> bool:
        opened = self.opened_at.get(service)
        if opened is None:
            return False
        if (time.monotonic() - opened) >= self.reset_timeout_s:
            # Half-open: allow next probe
            self.opened_at.pop(service, None)
            self.failures[service] = 0
            return False
        return True

    def record_success(self, service: str) -> None:
        self.failures[service] = 0
        self.opened_at.pop(service, None)

    def record_failure(self, service: str) -> None:
        count = self.failures.get(service, 0) + 1
        self.failures[service] = count
        if count >= self.failure_threshold:
            self.opened_at[service] = time.monotonic()


async def execute_with_recovery(
    service_name: str,
    fn: Callable[[], Awaitable[T]],
    circuit_breaker: CircuitBreaker,
    max_retries: int = 2,
    base_delay_s: float = 0.25,
    is_retryable: Optional[Callable[[Exception], bool]] = None,
) -> Dict[str, Any]:
    """Executes an async operation with circuit breaker and bounded exponential backoff + jitter."""
    if circuit_breaker.is_open(service_name):
        raise RuntimeError(f"Circuit breaker OPEN for '{service_name}'; skipping call.")

    t_start = time.perf_counter()
    last_exc: Optional[Exception] = None
    attempts = 0
    retry_log = []

    for attempt in range(max_retries + 1):
        attempts += 1
        try:
            result = await fn()
            circuit_breaker.record_success(service_name)
            return {
                "result": result,
                "attempts": attempts,
                "retries": attempt,
                "recovery_duration_ms": round((time.perf_counter() - t_start) * 1000.0, 2),
                "retry_log": retry_log,
                "recovered": attempt > 0,
            }
        except Exception as exc:
            last_exc = exc
            circuit_breaker.record_failure(service_name)
            can_retry = attempt < max_retries and (is_retryable(exc) if is_retryable else True)
            retry_log.append({
                "attempt": attempt + 1,
                "error": str(exc),
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "will_retry": can_retry,
            })
            if not can_retry:
                break
            delay = base_delay_s * (2 ** attempt) + random.uniform(0.0, 0.05)
            await asyncio.sleep(delay)

    raise RecoveryExhaustedError(
        message=f"'{service_name}' failed after {attempts} attempt(s): {last_exc}",
        attempts=attempts,
        retries=max(0, attempts - 1),
        recovery_duration_ms=round((time.perf_counter() - t_start) * 1000.0, 2),
        retry_log=retry_log,
    )


class RecoveryExhaustedError(RuntimeError):
    def __init__(
        self,
        message: str,
        attempts: int,
        retries: int,
        recovery_duration_ms: float,
        retry_log: list,
    ) -> None:
        super().__init__(message)
        self.attempts = attempts
        self.retries = retries
        self.recovery_duration_ms = recovery_duration_ms
        self.retry_log = retry_log
