from typing import Any, Dict, List, Optional
from app.core.config import get_settings
from app.schemas.api_schemas import (
    BudgetConfig,
    CandidateEvaluationSchema,
    ComplexityResult,
    RejectedAlternative,
    RoutingPlan,
)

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
    """Evaluates hard constraints and scores candidate execution pathways with explainable reasoning."""

    def __init__(self) -> None:
        self.settings = get_settings()

    def _score_model_candidate(
        self,
        role: str,
        complexity: ComplexityResult,
        policy_preset: str,
        budget: BudgetConfig,
        modality: str,
    ) -> Dict[str, Any]:
        level = complexity.complexity_level
        is_fast = role == "FAST_MODEL"

        # 1. Task-capability fit (0 - 40)
        if level == "EASY":
            cap_fit = 38.0 if is_fast else 28.0
        elif level == "MEDIUM":
            cap_fit = 26.0 if is_fast else 37.0
        else:
            cap_fit = 14.0 if is_fast else 40.0

        # 2. Active user policy alignment (0 - 25)
        if policy_preset in ("speed_priority", "token_economy"):
            if level == "COMPLEX":
                pol_fit = 10.0 if is_fast else 18.0
            else:
                pol_fit = 25.0 if is_fast else 8.0
        elif policy_preset == "quality_priority":
            pol_fit = 6.0 if is_fast else 25.0
        else:  # balanced
            if level == "EASY":
                pol_fit = 21.0 if is_fast else 11.0
            else:
                pol_fit = 11.0 if is_fast else 22.0

        # 3. Resource & latency budget fit (0 - 20)
        tight_time_or_tok = budget.max_time_ms <= 8000.0 or budget.max_tokens <= 2500
        if is_fast:
            res_fit = 19.0 if tight_time_or_tok else 18.0
        else:
            res_fit = 9.0 if tight_time_or_tok else 12.0

        # 4. Grounding / tool / modality synthesis fit (0 - 15)
        needs_multi_source = complexity.retrieval_required or complexity.tool_required or modality != "text"
        if needs_multi_source:
            ground_fit = 10.0 if is_fast else 14.0
        else:
            ground_fit = 12.0

        total = round(cap_fit + pol_fit + res_fit + ground_fit, 1)
        return {
            "total": total,
            "breakdown": {
                "complexity_capability_fit": cap_fit,
                "policy_alignment": pol_fit,
                "resource_budget_fit": res_fit,
                "grounding_modality_fit": ground_fit,
            },
        }

    def plan(
        self,
        complexity: ComplexityResult,
        modality: str = "text",
        budget: Optional[BudgetConfig] = None,
        policy_preset: str = "balanced",
        allowed_models: Optional[List[str]] = None,
        unavailable_models: Optional[List[str]] = None,
    ) -> RoutingPlan:
        preset = POLICY_PRESETS.get(policy_preset, POLICY_PRESETS["balanced"])
        budget = budget or BudgetConfig(
            max_time_ms=preset["max_time_ms"],
            max_model_calls=preset["max_model_calls"],
            max_tokens=preset["max_tokens"],
            max_cost_usd=preset["max_cost_usd"],
        )
        registry = get_model_registry()
        unavailable_set = set(unavailable_models or [])
        rejected: List[RejectedAlternative] = []
        decision_tree: List[Dict[str, Any]] = []
        reasons: List[str] = []

        # Evaluate primary inference candidates (FAST_MODEL & ADVANCED_MODEL)
        primary_models = [m for m in registry if m["role"] in ("FAST_MODEL", "ADVANCED_MODEL")]
        model_candidates: List[CandidateEvaluationSchema] = []
        eligible_entries: List[Dict[str, Any]] = []

        for m in primary_models:
            m_name = m["name"]
            m_role = m["role"]
            c_reasons: List[str] = []
            eligible = True
            decision_label = "Ranked lower"

            # Hard Constraint 1: Runtime availability / circuit breaker
            if m_name in unavailable_set:
                eligible = False
                decision_label = "Unavailable"
                c_reasons.append(
                    f"Model '{m_name}' is currently unavailable (provider circuit breaker open or excluded from active pool)."
                )
            # Hard Constraint 2: Allowed-models policy
            elif allowed_models and m_name not in allowed_models:
                eligible = False
                decision_label = "Ineligible"
                c_reasons.append(
                    f"Excluded by configured allowed_models policy ({', '.join(allowed_models)})."
                )
            # Hard Constraint 3: Cost / budget floor for ADVANCED_MODEL
            elif m_role == "ADVANCED_MODEL" and budget.max_cost_usd < 0.002:
                eligible = False
                decision_label = "Ineligible"
                c_reasons.append(
                    f"Budget max_cost_usd (${budget.max_cost_usd:.4f}) is below the $0.0020 threshold for ADVANCED_MODEL."
                )

            meets_req = True
            if m_role == "FAST_MODEL" and complexity.complexity_level == "COMPLEX" and policy_preset == "quality_priority":
                meets_req = False
                c_reasons.append(
                    f"Query complexity is {complexity.complexity_level} ({complexity.complexity_score}/100) under quality_priority policy."
                )

            score_info = self._score_model_candidate(m_role, complexity, policy_preset, budget, modality)
            suitability = score_info["total"] if eligible else None

            if not eligible:
                rejected.append(
                    RejectedAlternative(
                        model=m_name,
                        reason=c_reasons[0],
                        decision_label=decision_label,
                    )
                )

            entry = {
                "meta": m,
                "eligible": eligible,
                "meets_requirements": meets_req,
                "suitability_score": suitability,
                "score_breakdown": score_info["breakdown"],
                "decision_label": decision_label,
                "reasons": c_reasons,
            }
            if eligible:
                eligible_entries.append(entry)
            else:
                model_candidates.append(
                    CandidateEvaluationSchema(
                        candidate_id=f"model_{m_role.lower()}",
                        label=m_name,
                        category="model",
                        model=m_name,
                        role=m_role,
                        eligible=False,
                        meets_requirements=meets_req,
                        suitability_score=None,
                        decision_label=decision_label,
                        reasons=c_reasons,
                        score_breakdown=score_info["breakdown"],
                        estimated_latency_ms=m["avg_latency_ms"],
                        estimated_cost_per_1k_usd=m["cost_per_1k_tokens"],
                        is_estimate=True,
                    )
                )

        # Fallback safety if every candidate was blocked by constraints
        if not eligible_entries:
            fallback_m = primary_models[0]
            fallback_score = self._score_model_candidate(
                fallback_m["role"], complexity, policy_preset, budget, modality
            )
            selected_entry = {
                "meta": fallback_m,
                "eligible": False,
                "meets_requirements": False,
                "suitability_score": fallback_score["total"],
                "score_breakdown": fallback_score["breakdown"],
                "decision_label": "Selected",
                "reasons": ["Emergency fallback selection because all primary candidates failed hard constraints."],
            }
            selected = fallback_m
        else:
            eligible_entries.sort(key=lambda e: e["suitability_score"] or 0.0, reverse=True)
            selected_entry = eligible_entries[0]
            selected = selected_entry["meta"]
            selected_entry["decision_label"] = "Selected"

            if selected["role"] == "FAST_MODEL":
                selected_entry["reasons"].append(
                    f"Complexity was {complexity.complexity_level} ({complexity.complexity_score}/100); Fast Model satisfied {', '.join(complexity.reasoning_requirements)}."
                )
            else:
                selected_entry["reasons"].append(
                    f"Complexity was {complexity.complexity_level} ({complexity.complexity_score}/100) requiring {', '.join(complexity.reasoning_requirements)}; Advanced Model provided stronger synthesis fit."
                )
            selected_entry["reasons"].append(
                f"Ranked highest among eligible candidates (suitability {selected_entry['suitability_score']}/100) under '{policy_preset}' policy."
            )
            if not complexity.retrieval_required:
                selected_entry["reasons"].append("No external document retrieval was necessary.")
            if not complexity.tool_required:
                selected_entry["reasons"].append("No deterministic calculation tool was required.")

            for other in eligible_entries[1:]:
                om = other["meta"]
                other["decision_label"] = "Ranked lower"
                if om["role"] == "ADVANCED_MODEL":
                    other["reasons"].append(
                        f"Eligible (suitability {other['suitability_score']}/100), but extra reasoning capacity was not justified for {complexity.complexity_level} query under '{policy_preset}' policy (ranked behind {selected['name']} at {selected_entry['suitability_score']}/100)."
                    )
                else:
                    other["reasons"].append(
                        f"Eligible (suitability {other['suitability_score']}/100), but ranked lower than {selected['name']} ({selected_entry['suitability_score']}/100) for {complexity.complexity_level} reasoning needs under '{policy_preset}' policy."
                    )
                rejected.append(
                    RejectedAlternative(
                        model=om["name"],
                        reason=other["reasons"][-1],
                        decision_label="Ranked lower",
                    )
                )

            for entry in eligible_entries:
                em = entry["meta"]
                model_candidates.append(
                    CandidateEvaluationSchema(
                        candidate_id=f"model_{em['role'].lower()}",
                        label=em["name"],
                        category="model",
                        model=em["name"],
                        role=em["role"],
                        eligible=entry["eligible"],
                        meets_requirements=entry["meets_requirements"],
                        suitability_score=entry["suitability_score"],
                        decision_label=entry["decision_label"],
                        reasons=entry["reasons"],
                        score_breakdown=entry["score_breakdown"],
                        estimated_latency_ms=em["avg_latency_ms"],
                        estimated_cost_per_1k_usd=em["cost_per_1k_tokens"],
                        is_estimate=True,
                    )
                )

        if not eligible_entries:
            model_candidates.append(
                CandidateEvaluationSchema(
                    candidate_id=f"model_{selected['role'].lower()}",
                    label=selected["name"],
                    category="model",
                    model=selected["name"],
                    role=selected["role"],
                    eligible=False,
                    meets_requirements=False,
                    suitability_score=selected_entry["suitability_score"],
                    decision_label="Selected",
                    reasons=selected_entry["reasons"],
                    score_breakdown=selected_entry["score_breakdown"],
                    estimated_latency_ms=selected["avg_latency_ms"],
                    estimated_cost_per_1k_usd=selected["cost_per_1k_tokens"],
                    is_estimate=True,
                )
            )

        # Pathway augmentation candidates (RAG, Tools, Verification)
        verification_needed = bool(complexity.verification_required or preset["force_verification"])
        verifier_meta = next((m for m in registry if m["role"] == "VERIFICATION_MODEL"), selected)
        verifier_unavailable = verifier_meta["name"] in unavailable_set
        verifier_budget_ok = budget.max_tokens >= 200 and budget.max_model_calls >= 2

        rag_candidate = CandidateEvaluationSchema(
            candidate_id="pathway_rag",
            label=f"RAG + {selected['name']}",
            category="pathway",
            model=selected["name"],
            role="RETRIEVAL_AUGMENTED",
            eligible=True,
            meets_requirements=complexity.retrieval_required,
            suitability_score=89.0 if complexity.retrieval_required else 20.0,
            decision_label="Selected" if complexity.retrieval_required else "Not required",
            reasons=[
                "Document retrieval required by attached document IDs or query grounding signals."
                if complexity.retrieval_required
                else "No attached documents or document-grounding cues were detected in the query."
            ],
            score_breakdown={
                "retrieval_signal": 1.0 if complexity.retrieval_required else 0.0,
                "matched_terms": complexity.features.get("retrieval_hits", []),
            },
            estimated_latency_ms=15.0,
            estimated_cost_per_1k_usd=0.0,
            is_estimate=True,
        )

        tool_candidate = CandidateEvaluationSchema(
            candidate_id="pathway_tool",
            label=f"Deterministic Tools + {selected['name']}",
            category="pathway",
            model=selected["name"],
            role="TOOL_AUGMENTED",
            eligible=True,
            meets_requirements=complexity.tool_required,
            suitability_score=92.0 if complexity.tool_required else 15.0,
            decision_label="Selected" if complexity.tool_required else "Not required",
            reasons=[
                "Mathematical, percentage, CAGR, or unit conversion signals detected; deterministic AST calculator required."
                if complexity.tool_required
                else "No arithmetic expression or deterministic calculation pattern detected."
            ],
            score_breakdown={
                "tool_signal": 1.0 if complexity.tool_required else 0.0,
                "matched_terms": complexity.features.get("tool_hits", []),
                "has_math_expr": complexity.features.get("has_math_expr", False),
            },
            estimated_latency_ms=2.0,
            estimated_cost_per_1k_usd=0.0,
            is_estimate=True,
        )

        if verifier_unavailable and verification_needed:
            ver_label = "Unavailable"
            ver_eligible = False
            ver_reasons = [f"Verification model '{verifier_meta['name']}' is currently unavailable."]
        elif verification_needed and not verifier_budget_ok:
            ver_label = "Ineligible"
            ver_eligible = False
            ver_reasons = [
                f"Verification required, but remaining budget (max_tokens={budget.max_tokens}, max_model_calls={budget.max_model_calls}) is too tight."
            ]
        elif verification_needed:
            ver_label = "Selected"
            ver_eligible = True
            ver_reasons = [
                f"Verification scheduled using '{verifier_meta['name']}' due to "
                + (
                    "quality_priority policy."
                    if preset["force_verification"]
                    else "COMPLEX tier or RAG document grounding."
                )
            ]
        else:
            ver_label = "Not required"
            ver_eligible = True
            ver_reasons = [
                f"Low-risk {complexity.complexity_level} query under '{policy_preset}' policy; independent verification unnecessary."
            ]

        verifier_candidate = CandidateEvaluationSchema(
            candidate_id="pathway_verifier",
            label=f"{selected['name']} + Verification ({verifier_meta['name']})",
            category="pathway",
            model=verifier_meta["name"],
            role="VERIFICATION_MODEL",
            eligible=ver_eligible,
            meets_requirements=verification_needed,
            suitability_score=86.0 if verification_needed and ver_eligible else 25.0,
            decision_label=ver_label,
            reasons=ver_reasons,
            score_breakdown={"verification_required": verification_needed, "budget_ok": verifier_budget_ok},
            estimated_latency_ms=verifier_meta["avg_latency_ms"] if verification_needed else 0.0,
            estimated_cost_per_1k_usd=verifier_meta["cost_per_1k_tokens"] if verification_needed else 0.0,
            is_estimate=True,
        )

        candidate_evaluations = sorted(
            model_candidates, key=lambda c: (c.decision_label != "Selected", -(c.suitability_score or -1.0))
        ) + [rag_candidate, tool_candidate, verifier_candidate]

        reasons.extend(selected_entry["reasons"])
        if not self.settings.has_groq:
            reasons.append("Groq credentials unconfigured; inference runs in deterministic demo simulation.")

        # Decision tree (4 rules preserved + enriched)
        budget_downgraded = any(
            c.role == "ADVANCED_MODEL" and c.decision_label == "Ineligible" and "max_cost_usd" in " ".join(c.reasons)
            for c in model_candidates
        )
        decision_tree = [
            {
                "step": 1,
                "rule": "complexity_and_policy_check",
                "condition": f"complexity_level={complexity.complexity_level}, policy={policy_preset}",
                "evaluated_value": complexity.complexity_score,
                "threshold": 35.0,
                "outcome": f"target_role={selected['role']}",
            },
            {
                "step": 2,
                "rule": "budget_sufficiency_check",
                "condition": "max_cost_usd >= 0.002 for ADVANCED_MODEL",
                "evaluated_value": budget.max_cost_usd,
                "threshold": 0.002,
                "outcome": "downgraded_to_fast" if budget_downgraded else "budget_sufficient",
            },
            {
                "step": 3,
                "rule": "rag_and_tool_activation",
                "condition": "document_grounding or deterministic_computation needed",
                "evaluated_value": {"retrieval": complexity.retrieval_required, "tool": complexity.tool_required},
                "threshold": True,
                "outcome": f"rag={complexity.retrieval_required}, tool={complexity.tool_required}",
            },
            {
                "step": 4,
                "rule": "verification_policy_check",
                "condition": "COMPLEX task, RAG grounding, or quality_priority policy",
                "evaluated_value": verification_needed,
                "threshold": True,
                "outcome": "verification_scheduled" if verification_needed else "verification_deferred",
            },
        ]

        removed_names = [c.label for c in candidate_evaluations if c.decision_label in ("Ineligible", "Unavailable")]
        ranked_names = [f"{c.label} ({c.suitability_score})" for c in candidate_evaluations if c.category == "model" and c.eligible]

        decision_breakdown = [
            {"step": 1, "stage": "Query received", "status": "completed", "detail": f"Policy='{policy_preset}', modality='{modality}'."},
            {"step": 2, "stage": "Complexity evaluated", "status": "completed", "detail": f"{complexity.complexity_level} ({complexity.complexity_score}/100)."},
            {"step": 3, "stage": "Requirements identified", "status": "completed", "detail": f"Reasoning={', '.join(complexity.reasoning_requirements)}; RAG={complexity.retrieval_required}; Tool={complexity.tool_required}; Verify={verification_needed}."},
            {"step": 4, "stage": "Available candidates checked", "status": "completed", "detail": f"Evaluated {len(candidate_evaluations)} model and pathway candidates."},
            {"step": 5, "stage": "Ineligible / unavailable filtered", "status": "completed", "detail": ", ".join(removed_names) if removed_names else "All model candidates satisfied hard constraints."},
            {"step": 6, "stage": "Eligible candidates ranked", "status": "completed", "detail": " > ".join(ranked_names) if ranked_names else selected["name"]},
            {"step": 7, "stage": "Best suitable pathway selected", "status": "completed", "detail": f"Selected {selected['name']} ({selected['role']})."},
        ]

        # Backwards-compatible models_considered list
        models_considered = []
        for c in model_candidates:
            status_compat = "SELECTED" if c.decision_label == "Selected" else "REJECTED"
            models_considered.append({
                "model": c.model,
                "role": c.role,
                "status": status_compat,
                "decision_label": c.decision_label,
                "suitability_score": c.suitability_score,
                "reason": "; ".join(c.reasons),
            })
        models_considered.append({
            "model": verifier_meta["name"],
            "role": "VERIFICATION_MODEL",
            "status": "SELECTED" if ver_label == "Selected" else "DEFERRED",
            "decision_label": ver_label,
            "suitability_score": verifier_candidate.suitability_score,
            "reason": "; ".join(ver_reasons),
        })

        rejection_explanations = [
            {
                "candidate": c.label,
                "role": c.role,
                "decision_label": c.decision_label,
                "suitability_score": c.suitability_score,
                "reasons": c.reasons,
            }
            for c in candidate_evaluations
            if c.decision_label != "Selected"
        ]

        explanation = (
            f"Selected Groq {selected['role']} ('{selected['name']}') under '{policy_preset}' policy "
            f"for {complexity.complexity_level} query (suitability={selected_entry['suitability_score']}/100). "
            f"Retrieval={complexity.retrieval_required}, Tool={complexity.tool_required}, Verification={verification_needed}."
        )

        return RoutingPlan(
            selected_model=selected["name"],
            model_tier=selected["tier"],
            strategy=policy_preset,
            retrieval_required=complexity.retrieval_required,
            tool_required=complexity.tool_required,
            verification_required=verification_needed,
            multimodal_required=complexity.multimodal_required,
            reasons=reasons,
            models_considered=models_considered,
            candidate_evaluations=candidate_evaluations,
            decision_tree=decision_tree,
            decision_breakdown=decision_breakdown,
            selected_pathway_summary=selected_entry["reasons"],
            rejection_explanations=rejection_explanations,
            rejected_alternatives=rejected,
            explanation=explanation,
            policy_factors={
                "complexity_level": complexity.complexity_level,
                "complexity_score": complexity.complexity_score,
                "selected_role": selected["role"],
                "policy_preset": policy_preset,
                "budget_max_cost_usd": budget.max_cost_usd,
                "budget_max_time_ms": budget.max_time_ms,
                "budget_max_tokens": budget.max_tokens,
                "budget_max_model_calls": budget.max_model_calls,
                "modality": modality,
                "provider_mode": "live_groq" if self.settings.has_groq else "simulated_demo",
            },
        )
