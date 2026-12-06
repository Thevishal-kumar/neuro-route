from typing import Any, Dict, List, Optional
from app.core.config import get_settings
from app.schemas.api_schemas import BudgetConfig, ComplexityResult, RejectedAlternative, RoutingPlan

POLICY_PRESETS: Dict[str, Dict[str, Any]] = {
    "speed_priority": {
        "label": "Speed Priority",
        "prefer_fast": True,
        "force_verification": False,
        "max_cost_usd": 0.02,
        "max_time_ms": 8000.0,
        "max_tokens": 2500,
        "max_model_calls": 2,
        "max_retries": 1,
        "accept_threshold": 65.0,
    },
    "balanced": {
        "label": "Balanced Execution",
        "prefer_fast": False,
        "force_verification": False,
        "max_cost_usd": 0.10,
        "max_time_ms": 15000.0,
        "max_tokens": 6000,
        "max_model_calls": 4,
        "max_retries": 2,
        "accept_threshold": 75.0,
    },
    "quality_priority": {
        "label": "Quality Priority",
        "prefer_fast": False,
        "force_verification": True,
        "max_cost_usd": 0.25,
        "max_time_ms": 30000.0,
        "max_tokens": 10000,
        "max_model_calls": 6,
        "max_retries": 3,
        "accept_threshold": 82.0,
    },
    "token_economy": {
        "label": "Token Economy",
        "prefer_fast": True,
        "force_verification": False,
        "max_cost_usd": 0.005,
        "max_time_ms": 10000.0,
        "max_tokens": 1500,
        "max_model_calls": 2,
        "max_retries": 1,
        "accept_threshold": 70.0,
    },
}


def get_model_registry() -> List[Dict[str, Any]]:
    settings = get_settings()
    return [
        {
            "name": settings.groq_fast_model,
            "role": "FAST_MODEL",
            "tier": "lightweight",
            "provider": "groq",
            "cost_per_1k_tokens": 0.00005,
            "avg_latency_ms": 220.0,
            "max_context": 128000,
            "capabilities": ["text", "fast", "json"],
            "min_complexity": "EASY",
            "available": settings.has_groq,
        },
        {
            "name": settings.groq_advanced_model,
            "role": "ADVANCED_MODEL",
            "tier": "advanced",
            "provider": "groq",
            "cost_per_1k_tokens": 0.00059,
            "avg_latency_ms": 620.0,
            "max_context": 128000,
            "capabilities": ["text", "reasoning", "code", "json"],
            "min_complexity": "MEDIUM",
            "available": settings.has_groq,
        },
        {
            "name": settings.groq_verification_model,
            "role": "VERIFICATION_MODEL",
            "tier": "verifier",
            "provider": "groq",
            "cost_per_1k_tokens": 0.00059,
            "avg_latency_ms": 580.0,
            "max_context": 128000,
            "capabilities": ["text", "reasoning", "verification", "json"],
            "min_complexity": "COMPLEX",
            "available": settings.has_groq,
        },
    ]


MODEL_REGISTRY = get_model_registry()


class AdaptiveRoutingPolicyEngine:
    """Selects optimal Groq model role with an auditable decision tree and model comparison."""

    def __init__(self) -> None:
        self.settings = get_settings()

    def plan(
        self,
        complexity: ComplexityResult,
        modality: str = "text",
        budget: Optional[BudgetConfig] = None,
        policy_preset: str = "balanced",
        allowed_models: Optional[List[str]] = None,
    ) -> RoutingPlan:
        preset = POLICY_PRESETS.get(policy_preset, POLICY_PRESETS["balanced"])
        budget = budget or BudgetConfig(
            max_time_ms=preset["max_time_ms"],
            max_model_calls=preset["max_model_calls"],
            max_tokens=preset["max_tokens"],
            max_cost_usd=preset["max_cost_usd"],
        )
        registry = get_model_registry()
        rejected: List[RejectedAlternative] = []
        decision_tree: List[Dict[str, Any]] = []
        reasons: List[str] = []

        # Rule 1: Complexity threshold evaluation
        if preset["prefer_fast"] and complexity.complexity_level != "COMPLEX":
            target_role = "FAST_MODEL"
            reasons.append(f"Policy '{policy_preset}' prioritizes fast inference for {complexity.complexity_level} tasks.")
        elif policy_preset == "quality_priority":
            target_role = "ADVANCED_MODEL"
            reasons.append("Policy 'quality_priority' enforces ADVANCED_MODEL for maximum reasoning depth.")
        elif complexity.complexity_level == "EASY":
            target_role = "FAST_MODEL"
            reasons.append(f"Low task complexity ({complexity.complexity_score}/100, EASY) fits FAST_MODEL.")
        else:
            target_role = "ADVANCED_MODEL"
            reasons.append(f"{complexity.complexity_level} complexity ({complexity.complexity_score}/100) requires multi-step reasoning.")

        decision_tree.append({
            "step": 1,
            "rule": "complexity_and_policy_check",
            "condition": f"complexity_level={complexity.complexity_level}, policy={policy_preset}",
            "evaluated_value": complexity.complexity_score,
            "threshold": 35.0,
            "outcome": f"target_role={target_role}",
        })

        # Rule 2: Budget sufficiency check
        budget_downgraded = False
        if target_role == "ADVANCED_MODEL" and budget.max_cost_usd < 0.002:
            budget_downgraded = True
            rejected.append(
                RejectedAlternative(
                    model=self.settings.groq_advanced_model,
                    reason=f"Budget max_cost_usd (${budget.max_cost_usd:.4f}) below $0.002 threshold for ADVANCED_MODEL.",
                )
            )
            target_role = "FAST_MODEL"
            reasons.append("Downgraded to FAST_MODEL due to tight cost budget constraint.")
        else:
            reasons.append(f"Available budget (${budget.max_cost_usd:.4f}, {budget.max_tokens} tokens) is sufficient.")

        decision_tree.append({
            "step": 2,
            "rule": "budget_sufficiency_check",
            "condition": "max_cost_usd >= 0.002 for ADVANCED_MODEL",
            "evaluated_value": budget.max_cost_usd,
            "threshold": 0.002,
            "outcome": "downgraded_to_fast" if budget_downgraded else "budget_sufficient",
        })

        # Rule 3: Conditional RAG & Tool activation
        decision_tree.append({
            "step": 3,
            "rule": "rag_and_tool_activation",
            "condition": "document_grounding or deterministic_computation needed",
            "evaluated_value": {"retrieval": complexity.retrieval_required, "tool": complexity.tool_required},
            "threshold": True,
            "outcome": f"rag={complexity.retrieval_required}, tool={complexity.tool_required}",
        })

        verification_required = bool(complexity.verification_required or preset["force_verification"])
        decision_tree.append({
            "step": 4,
            "rule": "verification_policy_check",
            "condition": "COMPLEX task, RAG grounding, or quality_priority policy",
            "evaluated_value": verification_required,
            "threshold": True,
            "outcome": "verification_scheduled" if verification_required else "verification_deferred",
        })

        selected = next((m for m in registry if m["role"] == target_role), registry[0])
        if allowed_models and selected["name"] not in allowed_models:
            fallback = next((m for m in registry if m["name"] in allowed_models), None)
            if fallback:
                rejected.append(RejectedAlternative(model=selected["name"], reason="Excluded by configured allowed_models policy."))
                selected = fallback

        models_considered = []
        for m in registry:
            if m["name"] == selected["name"]:
                models_considered.append({
                    "model": m["name"],
                    "role": m["role"],
                    "status": "SELECTED",
                    "reason": "; ".join(reasons),
                })
            else:
                rej = next((r for r in rejected if r.model == m["name"]), None)
                reason_text = (
                    rej.reason if rej else
                    ("Deferred until post-generation evaluation stage." if m["role"] == "VERIFICATION_MODEL"
                     else f"Not selected; {selected['role']} matched {complexity.complexity_level} complexity & '{policy_preset}' policy.")
                )
                if not rej:
                    rejected.append(RejectedAlternative(model=m["name"], reason=reason_text))
                models_considered.append({
                    "model": m["name"],
                    "role": m["role"],
                    "status": "DEFERRED" if m["role"] == "VERIFICATION_MODEL" else "REJECTED",
                    "reason": reason_text,
                })

        explanation = (
            f"Selected Groq {selected['role']} ('{selected['name']}') under '{policy_preset}' policy "
            f"for {complexity.complexity_level} query. Retrieval={complexity.retrieval_required}, "
            f"Tool={complexity.tool_required}, Verification={verification_required}."
        )

        return RoutingPlan(
            selected_model=selected["name"],
            model_tier=selected["tier"],
            strategy=policy_preset,
            retrieval_required=complexity.retrieval_required,
            tool_required=complexity.tool_required,
            verification_required=verification_required,
            multimodal_required=complexity.multimodal_required,
            reasons=reasons,
            models_considered=models_considered,
            decision_tree=decision_tree,
            rejected_alternatives=rejected,
            explanation=explanation,
            policy_factors={
                "complexity_level": complexity.complexity_level,
                "selected_role": selected["role"],
                "policy_preset": policy_preset,
                "budget_max_cost_usd": budget.max_cost_usd,
                "budget_max_time_ms": budget.max_time_ms,
                "budget_max_tokens": budget.max_tokens,
                "modality": modality,
            },
        )
