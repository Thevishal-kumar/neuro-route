import json
import time
from typing import Any, Dict, List, Optional
from app.core.config import get_settings


class VerificationEngine:
    """Independent verification combining fast deterministic checks with optional LLM-as-judge verification."""

    async def verify(
        self,
        query: str,
        answer: str,
        generator_model: str,
        retrieved_chunks: List[Dict[str, Any]],
        tool_outputs: List[Dict[str, Any]],
        model_provider: Optional[Any] = None,
        use_llm_verifier: bool = True,
        max_retries: int = 1,
    ) -> Dict[str, Any]:
        start = time.perf_counter()
        settings = get_settings()
        verifier_model = settings.groq_verification_model

        issues: List[str] = []
        if len(answer.strip()) < 15:
            issues.append("Response is too short to adequately answer the query.")
        if "not completely sure" in answer.lower():
            issues.append("Response expresses high uncertainty.")
        if tool_outputs:
            for t in tool_outputs:
                res_str = str(t.get("result", "")).replace("%", "")
                if t.get("success") and res_str and res_str not in answer:
                    issues.append("Response did not incorporate verified tool output.")
        if retrieved_chunks and len(answer.strip()) < 30:
            issues.append("Response does not sufficiently synthesize retrieved document chunks.")

        tokens_used = 0
        cost_usd = 0.0
        model_calls = 0
        method = "deterministic_grounding_and_consistency_check"
        is_live = False

        # Invoke live LLM verifier when deterministic checks pass, provider has live credentials, and enabled
        if (
            not issues
            and use_llm_verifier
            and model_provider is not None
            and getattr(model_provider, "_client", None) is not None
        ):
            evidence_block = "\n".join(
                f"- [{c.get('filename', 'doc')}]: {c.get('content', '')[:300]}"
                for c in retrieved_chunks[:3]
            )
            tool_block = "\n".join(
                f"- {t.get('tool', 'tool')}: {t.get('result', '')}"
                for t in tool_outputs
            )
            judge_prompt = (
                "You are an independent factual verification judge. "
                "Evaluate if the candidate answer accurately and consistently answers the question, "
                "matches any provided evidence/tool outputs, and avoids hallucinations.\n"
                "Respond ONLY with valid JSON: {\"passed\": true|false, \"issues\": [\"...\"], \"summary\": \"...\"}.\n\n"
                f"Question: {query[:600]}\n"
                f"Candidate Answer: {answer[:1500]}\n"
                + (f"Retrieved Evidence:\n{evidence_block}\n" if evidence_block else "")
                + (f"Tool Outputs:\n{tool_block}\n" if tool_block else "")
            )
            try:
                v_res = await model_provider.generate(
                    model_name=verifier_model,
                    prompt=judge_prompt,
                    json_mode=True,
                    max_retries=max_retries,
                )
                tokens_used = int(v_res.get("total_tokens", 0))
                cost_usd = float(v_res.get("cost_usd", 0.0))
                model_calls = 1 + int(v_res.get("retries", 0))
                is_live = bool(v_res.get("is_live", False))
                method = "hybrid_deterministic_plus_llm_judge"

                parsed = json.loads(v_res.get("text", "{}"))
                llm_issues = parsed.get("issues") or []
                if isinstance(llm_issues, list):
                    issues.extend(str(item) for item in llm_issues if str(item).strip())
                llm_passed = parsed.get("passed", True)
                if llm_passed is False and not issues:
                    issues.append(str(parsed.get("summary") or "Verifier model flagged answer inconsistency."))
            except Exception as exc:
                # Non-fatal fallback: keep deterministic verification verdict if JSON/API fails
                method = f"deterministic_fallback ({type(exc).__name__})"

        passed = len(issues) == 0
        return {
            "verifier_model": verifier_model,
            "method": method,
            "passed": passed,
            "issues": issues,
            "summary": "Verification passed." if passed else f"Verification flagged: {'; '.join(issues)}",
            "latency_ms": round((time.perf_counter() - start) * 1000.0, 2),
            "tokens": tokens_used,
            "cost_usd": round(cost_usd, 6),
            "model_calls": model_calls,
            "is_live": is_live,
        }
