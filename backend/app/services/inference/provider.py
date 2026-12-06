import time
from typing import Any, AsyncIterator, Dict, List, Optional
from groq import APIConnectionError, APIStatusError, APITimeoutError, AsyncGroq, NotFoundError, RateLimitError
from app.core.config import get_settings
from app.services.recovery.handler import CircuitBreaker, RecoveryExhaustedError, execute_with_recovery


def _is_retryable_groq_error(exc: Exception) -> bool:
    if isinstance(exc, (RateLimitError, APITimeoutError, APIConnectionError)):
        return True
    if isinstance(exc, APIStatusError) and getattr(exc, "status_code", 0) >= 500:
        return True
    return False


class GroqProviderService:
    """Official Groq SDK async inference service with text, JSON, and streaming support."""

    def __init__(self) -> None:
        self.settings = get_settings()
        self.pricing_per_1k = {
            self.settings.groq_fast_model: 0.00005,
            self.settings.groq_advanced_model: 0.00059,
            self.settings.groq_verification_model: 0.00059,
        }
        self._client: Optional[AsyncGroq] = (
            AsyncGroq(api_key=self.settings.groq_api_key, timeout=30.0)
            if self.settings.has_groq
            else None
        )
        self.circuit_breaker = CircuitBreaker(failure_threshold=3, reset_timeout_s=30.0)

    def _build_messages(
        self,
        prompt: str,
        context_chunks: Optional[List[Dict[str, Any]]] = None,
        tool_outputs: Optional[List[Dict[str, Any]]] = None,
    ) -> List[Dict[str, str]]:
        full_prompt = prompt
        if context_chunks:
            ctx = "\n\n".join(
                f"[Source: {c.get('filename', 'doc')}] {c.get('content', '')}"
                for c in context_chunks[:4]
            )
            full_prompt = f"Context:\n{ctx}\n\nQuestion: {prompt}"
        if tool_outputs:
            t_str = "\n".join(f"Tool {t.get('tool')}: {t.get('result')}" for t in tool_outputs)
            full_prompt = f"{full_prompt}\n\nVerified Tool Outputs:\n{t_str}"
        return [
            {"role": "system", "content": "You are NeuroRoute, an accurate, concise AI assistant."},
            {"role": "user", "content": full_prompt},
        ]

    async def generate(
        self,
        model_name: str,
        prompt: str,
        context_chunks: Optional[List[Dict[str, Any]]] = None,
        tool_outputs: Optional[List[Dict[str, Any]]] = None,
        force_low_confidence_demo: bool = False,
        json_mode: bool = False,
        max_retries: int = 2,
    ) -> Dict[str, Any]:
        start = time.perf_counter()

        if self._client is not None and not force_low_confidence_demo:
            messages = self._build_messages(prompt, context_chunks, tool_outputs)
            kwargs: Dict[str, Any] = {
                "model": model_name,
                "messages": messages,
                "temperature": 0.2,
            }
            if json_mode:
                kwargs["response_format"] = {"type": "json_object"}

            async def _call():
                return await self._client.chat.completions.create(**kwargs)

            try:
                rec = await execute_with_recovery(
                    service_name=f"groq:{model_name}",
                    fn=_call,
                    circuit_breaker=self.circuit_breaker,
                    max_retries=max_retries,
                    is_retryable=_is_retryable_groq_error,
                )
                resp = rec["result"]
                usage = resp.usage
                in_tok = usage.prompt_tokens if usage else 0
                out_tok = usage.completion_tokens if usage else 0
                total_tok = usage.total_tokens if usage else (in_tok + out_tok)
                cost = (total_tok / 1000.0) * self.pricing_per_1k.get(model_name, 0.0005)
                elapsed_ms = round((time.perf_counter() - start) * 1000.0, 2)
                return {
                    "text": resp.choices[0].message.content or "",
                    "model": model_name,
                    "provider": "groq",
                    "input_tokens": in_tok,
                    "output_tokens": out_tok,
                    "total_tokens": total_tok,
                    "cost_usd": round(cost, 6),
                    "latency_ms": elapsed_ms,
                    "is_live": True,
                    "is_actual_usage": True,
                    "retries": rec["retries"],
                    "recovered": rec["recovered"],
                    "recovery_duration_ms": rec["recovery_duration_ms"],
                    "retry_log": rec["retry_log"],
                }
            except (RecoveryExhaustedError, NotFoundError, RateLimitError, APITimeoutError, APIConnectionError, APIStatusError, RuntimeError) as exc:
                raise RuntimeError(f"Groq API error for model '{model_name}': {exc}") from exc

        return self._simulated_generate(
            model_name=model_name,
            prompt=prompt,
            context_chunks=context_chunks or [],
            tool_outputs=tool_outputs or [],
            force_low_confidence_demo=force_low_confidence_demo,
            start=start,
        )

    async def stream_generate(
        self,
        model_name: str,
        prompt: str,
        context_chunks: Optional[List[Dict[str, Any]]] = None,
        tool_outputs: Optional[List[Dict[str, Any]]] = None,
    ) -> AsyncIterator[str]:
        if self._client is None:
            sim = self._simulated_generate(model_name, prompt, context_chunks or [], tool_outputs or [], False, time.perf_counter())
            for word in sim["text"].split(" "):
                yield word + " "
            return

        messages = self._build_messages(prompt, context_chunks, tool_outputs)
        stream = await self._client.chat.completions.create(
            model=model_name,
            messages=messages,
            temperature=0.2,
            stream=True,
        )
        async for chunk in stream:
            delta = chunk.choices[0].delta.content if chunk.choices else None
            if delta:
                yield delta

    def _simulated_generate(
        self,
        model_name: str,
        prompt: str,
        context_chunks: List[Dict[str, Any]],
        tool_outputs: List[Dict[str, Any]],
        force_low_confidence_demo: bool,
        start: float,
    ) -> Dict[str, Any]:
        q_lower = prompt.lower()
        if force_low_confidence_demo and model_name == self.settings.groq_fast_model:
            text = "I am not completely sure, but it might be related to standard software patterns."
        elif tool_outputs:
            t_summary = "; ".join(f"{t.get('tool')}: {t.get('result')}" for t in tool_outputs)
            text = (
                f"Based on deterministic tool execution ({t_summary}), "
                f"the computed result for '{prompt}' is {tool_outputs[0].get('result')}."
            )
        elif context_chunks:
            sources = ", ".join(sorted({c.get("filename", "document") for c in context_chunks}))
            snippet = context_chunks[0].get("content", "")[:220]
            text = (
                f"Based on retrieved evidence from [{sources}]: {snippet}... "
                f"In summary, the documents directly address '{prompt[:80]}' with grounded mechanisms."
            )
        elif "object-oriented programming" in q_lower:
            text = (
                "Object-oriented programming (OOP) is a programming paradigm organized around objects "
                "that bundle data (attributes) and behavior (methods), using encapsulation, inheritance, "
                "polymorphism, and abstraction to build modular, reusable software."
            )
        elif "multi-tenant" in q_lower or "saas" in q_lower or "microservices" in q_lower:
            text = (
                "A scalable multi-tenant SaaS backend requires: (1) Tenant-aware authentication & RBAC "
                "using JWTs with tenant_id claims; (2) Database isolation via schema-per-tenant or "
                "row-level security (RLS) with connection pooling; (3) Distributed caching (Redis) "
                "namespaced by tenant_id; and (4) Fault tolerance via circuit breakers, idempotency keys, "
                "and horizontal stateless replicas behind an API gateway."
            )
        else:
            text = (
                f"[Simulated Groq {model_name}] Structured response for: '{prompt[:120]}'. "
                f"Key considerations include clarity, correctness, and adherence to system constraints."
            )

        in_tok = max(12, len(prompt.split()) * 2 + len(context_chunks) * 40)
        out_tok = max(18, len(text.split()) * 2)
        total_tok = in_tok + out_tok
        cost = (total_tok / 1000.0) * self.pricing_per_1k.get(model_name, 0.0002)
        is_fast = model_name == self.settings.groq_fast_model
        elapsed_ms = round((time.perf_counter() - start) * 1000.0 + (35.0 if is_fast else 110.0), 2)

        return {
            "text": text,
            "model": model_name,
            "provider": "groq_simulated",
            "input_tokens": in_tok,
            "output_tokens": out_tok,
            "total_tokens": total_tok,
            "cost_usd": round(cost, 6),
            "latency_ms": elapsed_ms,
            "is_live": False,
            "is_actual_usage": False,
        }


ModelProviderLayer = GroqProviderService
