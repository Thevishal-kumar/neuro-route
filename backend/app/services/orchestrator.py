import time
import uuid
from typing import Any, Dict, List

from app.core.config import get_settings
from app.core.security import detect_prompt_injection, redact_secrets
from app.database.repository import repository
from app.services.monitoring.event_bus import event_bus
from app.schemas.api_schemas import (
    BudgetConfig,
    ConfidenceThresholds,
    QueryRequest,
    QueryResponse,
)
from app.services.budget.manager import ComputationalBudgetManager
from app.services.complexity.estimator import HybridComplexityEstimator
from app.services.confidence.evaluator import ConfidenceEvaluator
from app.services.escalation.controller import EscalationController
from app.services.graph_engine.dag import ExecutionDAG
from app.services.inference.provider import GroqProviderService
from app.services.multimodal.router import MultimodalRouter
from app.services.retrieval.rag_engine import HybridRAGEngine
from app.services.routing.policy_engine import AdaptiveRoutingPolicyEngine, get_model_registry
from app.services.tools.executor import SafeToolExecutor
from app.services.verification.verifier import VerificationEngine


class NeuroRouteOrchestrator:
    """Central adaptive inference orchestrator backed by MongoDB and Groq."""

    def __init__(self, rag_engine: HybridRAGEngine) -> None:
        self.complexity_estimator = HybridComplexityEstimator()
        self.routing_engine = AdaptiveRoutingPolicyEngine()
        self.model_provider = GroqProviderService()
        self.rag_engine = rag_engine
        self.tool_executor = SafeToolExecutor()
        self.multimodal_router = MultimodalRouter()
        self.confidence_evaluator = ConfidenceEvaluator()
        self.verifier = VerificationEngine()

    async def execute_query(self, req: QueryRequest, execution_id: str = "") -> QueryResponse:
        overall_start = time.perf_counter()
        execution_id = execution_id or f"exec_{uuid.uuid4().hex[:12]}"
        trace_id = f"trace_{uuid.uuid4().hex[:16]}"
        settings = get_settings()
        stored_cfg = await repository.get_settings()
        active_policy = req.policy_preset or stored_cfg.get("active_policy", "balanced")
        allowed_models = stored_cfg.get("allowed_models")
        max_retries = int(stored_cfg.get("max_retries", 2))

        sanitized_query, was_redacted = redact_secrets(req.query)
        inj = detect_prompt_injection(sanitized_query)

        await repository.create_initial_execution({
            "execution_id": execution_id,
            "trace_id": trace_id,
            "query": sanitized_query,
            "modality": req.modality or "text",
            "complexity_score": 0.0,
            "complexity_level": "PENDING",
            "selected_model": "routing...",
            "routing_policy": active_policy,
            "components_used": [],
            "final_answer": "",
            "status": "running",
            "termination_reason": "in_progress",
            "total_latency_ms": 0.0,
            "prompt_tokens": 0,
            "completion_tokens": 0,
            "total_tokens": 0,
            "estimated_cost_usd": 0.0,
            "confidence_score": 0.0,
            "escalation_count": 0,
            "is_live_inference": False,
            "error_message": "",
        })
        if was_redacted:
            await repository.save_recovery_event({
                "execution_id": execution_id,
                "severity": "info",
                "component": "security_guard",
                "event_type": "secret_redaction",
                "error_message": "Sensitive credential pattern redacted from execution logs.",
                "retry_count": 0,
                "recovery_action": "redacted_in_logs",
                "recovery_result": "success",
                "recovery_duration_ms": 0.0,
            })
        if inj["detected"]:
            await repository.save_recovery_event({
                "execution_id": execution_id,
                "severity": "warning",
                "component": "security_guard",
                "event_type": "prompt_injection_detected",
                "error_message": f"Matched patterns: {inj['matched_patterns']}",
                "retry_count": 0,
                "recovery_action": "flagged_in_audit_log",
                "recovery_result": "monitored",
                "recovery_duration_ms": 0.0,
            })

        await event_bus.emit(
            execution_id=execution_id,
            event_type="node_completed",
            source_node="query_endpoint",
            destination_node="orchestrator",
            component_name="Orchestrator Service",
            category="backend",
            source_file="app/services/orchestrator.py",
            function_name="NeuroRouteOrchestrator.execute_query",
            call_type="http_api",
            api_method="POST",
            api_endpoint="/api/v1/query",
            input_summary=sanitized_query[:120],
            output_summary=f"Initialized execution {execution_id} (policy={active_policy})",
            duration_ms=1.0,
        )

        budget_cfg = req.budget or BudgetConfig(
            max_time_ms=float(stored_cfg.get("max_time_ms", 15000.0)),
            max_tokens=int(stored_cfg.get("max_tokens", 6000)),
        )
        thresholds = req.thresholds or ConfidenceThresholds(
            accept_threshold=float(stored_cfg.get("accept_threshold", 75.0)),
        )
        budget = ComputationalBudgetManager(budget_cfg)
        escalation_ctrl = EscalationController(thresholds)

        # Optional strict prompt injection guardrail
        if inj["detected"] and bool(stored_cfg.get("block_prompt_injection", False)):
            total_latency_ms = round((time.perf_counter() - overall_start) * 1000.0, 2)
            blocked_msg = "Request blocked by NeuroRoute security policy due to detected prompt injection pattern."
            comp = self.complexity_estimator.estimate(sanitized_query, modality="text", has_documents=bool(req.document_ids))
            plan = self.routing_engine.plan(comp, modality="text", budget=budget_cfg, policy_preset=active_policy, allowed_models=allowed_models)
            conf = self.confidence_evaluator.evaluate(sanitized_query, blocked_msg, [], [], verification_passed=False, escalation_threshold=thresholds.accept_threshold)
            await repository.save_execution_bundle(
                execution_doc={
                    "execution_id": execution_id,
                    "trace_id": trace_id,
                    "query": sanitized_query,
                    "modality": req.modality or "text",
                    "complexity_score": comp.complexity_score,
                    "complexity_level": comp.complexity_level,
                    "selected_model": "security_blocked",
                    "routing_policy": plan.strategy,
                    "components_used": ["security_guard"],
                    "final_answer": blocked_msg,
                    "status": "failed",
                    "termination_reason": "blocked_prompt_injection",
                    "total_latency_ms": total_latency_ms,
                    "prompt_tokens": 0,
                    "completion_tokens": 0,
                    "total_tokens": 0,
                    "estimated_cost_usd": 0.0,
                    "confidence_score": 0.0,
                    "escalation_count": 0,
                    "is_live_inference": False,
                    "error_message": blocked_msg,
                },
                graph_doc={"execution_id": execution_id, "planned_graph": {"nodes": [], "edges": []}, "node_decisions": [], "nodes": [], "edges": []},
                routing_doc={"execution_id": execution_id, **plan.model_dump()},
                confidence_doc={"execution_id": execution_id, **conf.model_dump()},
                budget_doc={"execution_id": execution_id, **budget.status().model_dump()},
                escalations=[],
                model_usage_doc=None,
            )
            await event_bus.emit(
                execution_id=execution_id,
                event_type="execution_terminated",
                source_node="security_guard",
                destination_node="response_aggregator",
                component_name="Security Guard",
                category="backend",
                source_file="app/core/security.py",
                function_name="detect_prompt_injection",
                status="failed",
                error=blocked_msg,
                duration_ms=total_latency_ms,
            )
            return QueryResponse(
                execution_id=execution_id,
                trace_id=trace_id,
                query=sanitized_query,
                modality=req.modality or "text",
                complexity=comp,
                routing_plan=plan,
                planned_graph={"nodes": [], "edges": []},
                node_decisions=[],
                graph_nodes=[],
                graph_edges=[],
                confidence=conf,
                verification_result={"verifier_model": "security_guard", "passed": False, "issues": inj["matched_patterns"], "summary": blocked_msg},
                escalation_history=[],
                budget_status=budget.status(),
                retrieved_chunks=[],
                tool_outputs=[],
                final_answer=blocked_msg,
                total_latency_ms=total_latency_ms,
                total_tokens=0,
                estimated_cost_usd=0.0,
                termination_reason="blocked_prompt_injection",
                is_live_inference=False,
            )

        # 1. Modality detection
        modality = self.multimodal_router.detect_modality(
            req.modality, req.image_base64, req.audio_base64
        )

        # 2. Complexity estimation
        t_comp = time.perf_counter()
        complexity = self.complexity_estimator.estimate(
            sanitized_query, modality=modality, has_documents=bool(req.document_ids)
        )
        await event_bus.emit(
            execution_id=execution_id,
            event_type="node_completed",
            source_node="orchestrator",
            destination_node="complexity_analyzer",
            component_name="Complexity Analyzer",
            category="intelligence",
            source_file="app/services/complexity/estimator.py",
            function_name="HybridComplexityEstimator.estimate",
            input_summary=sanitized_query[:100],
            output_summary=f"{complexity.complexity_level} (score={complexity.complexity_score})",
            duration_ms=(time.perf_counter() - t_comp) * 1000.0,
        )

        # 3. Routing plan
        t_route = time.perf_counter()
        unavailable_models = [
            m["name"]
            for m in get_model_registry()
            if self.model_provider.circuit_breaker.is_open(f"groq:{m['name']}")
        ]
        plan = self.routing_engine.plan(
            complexity,
            modality=modality,
            budget=budget_cfg,
            policy_preset=active_policy,
            allowed_models=allowed_models,
            unavailable_models=unavailable_models,
        )
        await event_bus.emit(
            execution_id=execution_id,
            event_type="routing_decision",
            source_node="complexity_analyzer",
            destination_node="routing_engine",
            component_name="Adaptive Routing Engine",
            category="intelligence",
            source_file="app/services/routing/policy_engine.py",
            function_name="AdaptiveRoutingPolicyEngine.plan",
            input_summary=f"level={complexity.complexity_level}",
            output_summary=f"model={plan.selected_model}, rag={plan.retrieval_required}, tool={plan.tool_required}",
            duration_ms=(time.perf_counter() - t_route) * 1000.0,
            model_id=plan.selected_model,
            condition=f"complexity={complexity.complexity_level}",
        )

        # 4. Build initial DAG and snapshot Planned Graph
        dag = ExecutionDAG.build_initial_plan(plan, modality=modality)
        planned_graph = dag.snapshot_plan()

        retrieved_chunks: List[Dict[str, Any]] = []
        tool_outputs: List[Dict[str, Any]] = []
        gen_result: Dict[str, Any] = {}
        mm_result: Dict[str, Any] = {"is_live": True}
        verification_result: Dict[str, Any] = {
            "verifier_model": "none",
            "passed": True,
            "issues": [],
            "summary": "Verification not required for this query.",
        }

        async def _noop():
            return {"summary": "ok"}

        dag._handlers["input_norm"] = _noop
        dag._handlers["complexity"] = lambda: _async_val({"summary": f"{complexity.complexity_level} ({complexity.complexity_score})"})
        dag._handlers["router"] = lambda: _async_val({"summary": f"selected={plan.selected_model}"})

        if "multimodal" in dag.nodes:
            async def _mm():
                res = await self.multimodal_router.process(
                    modality, sanitized_query, req.image_base64, req.audio_base64
                )
                mm_result.update(res)
                budget.record(time_ms=res["latency_ms"])
                return {"latency_ms": res["latency_ms"], "summary": f"{res['adapter']} ({res['status']})"}
            dag._handlers["multimodal"] = _mm

        if "rag" in dag.nodes:
            async def _rag():
                t0 = time.perf_counter()
                try:
                    chunks = self.rag_engine.retrieve(
                        sanitized_query, top_k=4, document_ids=req.document_ids or None
                    )
                    retrieved_chunks.extend(chunks)
                    lat = round((time.perf_counter() - t0) * 1000.0, 2)
                    budget.record(time_ms=lat)
                    await event_bus.emit(
                        execution_id=execution_id,
                        event_type="node_completed",
                        source_node="routing_engine",
                        destination_node="rag",
                        component_name="RAG Retrieval Service",
                        category="rag",
                        source_file="app/services/retrieval/rag_engine.py",
                        function_name="HybridRAGEngine.retrieve",
                        input_summary=sanitized_query[:80],
                        output_summary=f"Retrieved {len(chunks)} chunks",
                        duration_ms=lat,
                    )
                    return {"latency_ms": lat, "summary": f"retrieved {len(chunks)} chunks"}
                except Exception as exc:
                    lat = round((time.perf_counter() - t0) * 1000.0, 2)
                    await repository.save_recovery_event({
                        "execution_id": execution_id,
                        "severity": "error",
                        "component": "rag_engine",
                        "event_type": "rag_retrieval_failure",
                        "error_message": str(exc),
                        "retry_count": 0,
                        "recovery_action": "degraded_without_context",
                        "recovery_result": "failed",
                        "recovery_duration_ms": lat,
                    })
                    await event_bus.emit(
                        execution_id=execution_id,
                        event_type="node_failed",
                        source_node="routing_engine",
                        destination_node="rag",
                        component_name="RAG Retrieval Service",
                        category="rag",
                        source_file="app/services/retrieval/rag_engine.py",
                        function_name="HybridRAGEngine.retrieve",
                        status="failed",
                        error=str(exc),
                        duration_ms=lat,
                    )
                    raise
            dag._handlers["rag"] = _rag

        if "tool" in dag.nodes:
            async def _tool():
                t0 = time.perf_counter()
                try:
                    res = self.tool_executor.execute(sanitized_query)
                    if not res.get("success", True):
                        raise RuntimeError(res.get("details", "Tool execution error"))
                    tool_outputs.append(res)
                    budget.record(time_ms=res["latency_ms"])
                    await event_bus.emit(
                        execution_id=execution_id,
                        event_type="tool_completed",
                        source_node="routing_engine",
                        destination_node="tool",
                        component_name="Tool Execution Service",
                        category="execution",
                        source_file="app/services/tools/executor.py",
                        function_name="SafeToolExecutor.execute",
                        input_summary=sanitized_query[:80],
                        output_summary=f"{res['tool']}={res['result']}",
                        duration_ms=res["latency_ms"],
                    )
                    return {"latency_ms": res["latency_ms"], "summary": f"{res['tool']}={res['result']}"}
                except Exception as exc:
                    lat = round((time.perf_counter() - t0) * 1000.0, 2)
                    await repository.save_recovery_event({
                        "execution_id": execution_id,
                        "severity": "error",
                        "component": "tool_executor",
                        "event_type": "tool_execution_failure",
                        "error_message": str(exc),
                        "retry_count": 0,
                        "recovery_action": "reported_tool_error",
                        "recovery_result": "failed",
                        "recovery_duration_ms": lat,
                    })
                    await event_bus.emit(
                        execution_id=execution_id,
                        event_type="node_failed",
                        source_node="routing_engine",
                        destination_node="tool",
                        component_name="Tool Execution Service",
                        category="execution",
                        source_file="app/services/tools/executor.py",
                        function_name="SafeToolExecutor.execute",
                        status="failed",
                        error=str(exc),
                        duration_ms=lat,
                    )
                    raise
            dag._handlers["tool"] = _tool

        async def _gen():
            if not budget.can_afford(est_tokens=300, est_cost_usd=0.0005, is_model_call=True):
                dag.mark_skipped("generator", budget.exhaustion_reason)
                return {"summary": "skipped_budget"}
            try:
                gen_prompt = sanitized_query
                if mm_result.get("extracted_context") and modality != "text":
                    gen_prompt = f"{mm_result['extracted_context']}\n\nUser Question: {sanitized_query}"
                res = await self.model_provider.generate(
                    model_name=plan.selected_model,
                    prompt=gen_prompt,
                    context_chunks=retrieved_chunks,
                    tool_outputs=tool_outputs,
                    force_low_confidence_demo=req.force_low_confidence_demo,
                    max_retries=max_retries,
                )
            except Exception as exc:
                await repository.save_recovery_event({
                    "execution_id": execution_id,
                    "severity": "error",
                    "component": f"groq:{plan.selected_model}",
                    "event_type": "groq_api_failure",
                    "error_message": str(exc),
                    "retry_count": max_retries,
                    "recovery_action": "bounded_retry_exhausted",
                    "recovery_result": "failed",
                    "recovery_duration_ms": 0.0,
                })
                await event_bus.emit(
                    execution_id=execution_id,
                    event_type="node_failed",
                    source_node="routing_engine",
                    destination_node="generator",
                    component_name=f"Groq Model ({plan.selected_model})",
                    category="execution",
                    source_file="app/services/inference/provider.py",
                    function_name="GroqProviderService.generate",
                    call_type="external_groq",
                    status="failed",
                    error=str(exc),
                    model_id=plan.selected_model,
                )
                raise
            if res.get("recovered"):
                await repository.save_recovery_event({
                    "execution_id": execution_id,
                    "severity": "warning",
                    "component": f"groq:{plan.selected_model}",
                    "event_type": "groq_retry_recovered",
                    "error_message": str(res.get("retry_log", [])),
                    "retry_count": res.get("retries", 0),
                    "recovery_action": "exponential_backoff_retry",
                    "recovery_result": "success",
                    "recovery_duration_ms": res.get("recovery_duration_ms", 0.0),
                })
            gen_result.update(res)
            budget.record(
                time_ms=res["latency_ms"],
                model_calls=1 + int(res.get("retries", 0)),
                tokens=res["total_tokens"],
                cost_usd=res["cost_usd"],
            )
            await event_bus.emit(
                execution_id=execution_id,
                event_type="node_completed",
                source_node="routing_engine",
                destination_node="generator",
                component_name=f"Groq Model ({plan.selected_model})",
                category="execution",
                source_file="app/services/inference/provider.py",
                function_name="GroqProviderService.generate",
                call_type="external_groq",
                input_summary=sanitized_query[:100],
                output_summary=res["text"][:120],
                duration_ms=res["latency_ms"],
                model_id=plan.selected_model,
                token_usage={
                    "input_tokens": res["input_tokens"],
                    "output_tokens": res["output_tokens"],
                    "total_tokens": res["total_tokens"],
                },
            )
            return {
                "latency_ms": res["latency_ms"],
                "tokens": res["total_tokens"],
                "cost_usd": res["cost_usd"],
                "summary": res["text"][:100],
            }

        dag._handlers["generator"] = _gen

        conf_holder: Dict[str, Any] = {}

        async def _conf():
            c = self.confidence_evaluator.evaluate(
                query=sanitized_query,
                answer=gen_result.get("text", ""),
                retrieved_chunks=retrieved_chunks,
                tool_outputs=tool_outputs,
                verification_passed=True,
                escalation_threshold=thresholds.accept_threshold,
                force_low_confidence_demo=req.force_low_confidence_demo,
            )
            conf_holder["obj"] = c
            return {"summary": f"score={c.confidence_score}"}

        dag._handlers["confidence"] = _conf

        if "verifier" in dag.nodes:
            async def _ver():
                if not budget.can_afford(est_tokens=200, est_cost_usd=0.0005, is_model_call=True):
                    dag.mark_skipped("verifier", budget.exhaustion_reason)
                    return {"summary": "skipped_budget"}
                vres = await self.verifier.verify(
                    sanitized_query,
                    gen_result.get("text", ""),
                    plan.selected_model,
                    retrieved_chunks,
                    tool_outputs,
                    model_provider=self.model_provider,
                    use_llm_verifier=(not req.force_low_confidence_demo),
                    max_retries=max_retries,
                )
                verification_result.update(vres)
                budget.record(
                    time_ms=vres["latency_ms"],
                    model_calls=int(vres.get("model_calls", 0)),
                    tokens=int(vres.get("tokens", 0)),
                    cost_usd=float(vres.get("cost_usd", 0.0)),
                )
                await event_bus.emit(
                    execution_id=execution_id,
                    event_type="node_completed",
                    source_node="confidence",
                    destination_node="verifier",
                    component_name="Verification Engine",
                    category="verification",
                    source_file="app/services/verification/verifier.py",
                    function_name="VerificationEngine.verify",
                    call_type="external_groq" if vres.get("is_live") else "internal_python",
                    input_summary=sanitized_query[:80],
                    output_summary=vres.get("summary", "verified")[:120],
                    duration_ms=vres["latency_ms"],
                    model_id=vres.get("verifier_model"),
                )
                return {
                    "latency_ms": vres["latency_ms"],
                    "tokens": vres.get("tokens", 0),
                    "cost_usd": vres.get("cost_usd", 0.0),
                    "summary": vres["summary"],
                }
            dag._handlers["verifier"] = _ver

        # Execute initial DAG
        await dag.run_ready_nodes(max_parallel=budget_cfg.max_parallel)

        ver_passed = bool(verification_result.get("passed", True))
        confidence = conf_holder.get("obj") or self.confidence_evaluator.evaluate(
            sanitized_query,
            gen_result.get("text", ""),
            retrieved_chunks,
            tool_outputs,
            verification_passed=ver_passed,
            escalation_threshold=thresholds.accept_threshold,
        )
        if not ver_passed:
            confidence = self.confidence_evaluator.evaluate(
                sanitized_query,
                gen_result.get("text", ""),
                retrieved_chunks,
                tool_outputs,
                verification_passed=False,
                escalation_threshold=thresholds.accept_threshold,
                force_low_confidence_demo=req.force_low_confidence_demo,
            )

        # Escalation loop
        termination_reason = "confidence_accepted"
        current_model = plan.selected_model
        should_esc, action, term_reason = escalation_ctrl.should_escalate(
            confidence, budget, current_model
        )
        if term_reason:
            termination_reason = term_reason

        if should_esc and action == "escalate_to_advanced_model":
            prev_conf = confidence.confidence_score
            budget.record(escalations=1)
            adv_model = settings.groq_advanced_model
            esc_node_id = "escalation_advanced"
            dag.add_node(
                esc_node_id,
                f"Escalated Inference ({adv_model})",
                "escalation",
                ["confidence"],
            )
            try:
                res2 = await self.model_provider.generate(
                    model_name=adv_model,
                    prompt=sanitized_query,
                    context_chunks=retrieved_chunks,
                    tool_outputs=tool_outputs,
                    force_low_confidence_demo=False,
                    max_retries=max_retries,
                )
                gen_result.update(res2)
                current_model = adv_model
                budget.record(
                    time_ms=res2["latency_ms"],
                    model_calls=1 + int(res2.get("retries", 0)),
                    tokens=res2["total_tokens"],
                    cost_usd=res2["cost_usd"],
                )
                dag.nodes[esc_node_id].status = "escalated"
                dag.nodes[esc_node_id].latency_ms = res2["latency_ms"]
                dag.nodes[esc_node_id].tokens = res2["total_tokens"]
                dag.nodes[esc_node_id].estimated_cost_usd = res2["cost_usd"]
                dag.nodes[esc_node_id].output_ref = res2["text"][:120]

                confidence = self.confidence_evaluator.evaluate(
                    sanitized_query,
                    gen_result.get("text", ""),
                    retrieved_chunks,
                    tool_outputs,
                    verification_passed=True,
                    escalation_threshold=thresholds.accept_threshold,
                    force_low_confidence_demo=False,
                )
                escalation_ctrl.record_escalation(
                    reason=f"Initial confidence {prev_conf} below threshold {thresholds.accept_threshold}",
                    action_taken=f"escalate_to_advanced_model ({adv_model})",
                    previous_confidence=prev_conf,
                    updated_confidence=confidence.confidence_score,
                )
                termination_reason = "escalated_and_accepted"
            except Exception as exc:
                dag.nodes[esc_node_id].status = "failed"
                dag.nodes[esc_node_id].error_details = str(exc)
                await repository.save_recovery_event({
                    "execution_id": execution_id,
                    "severity": "error",
                    "component": f"groq:{adv_model}",
                    "event_type": "groq_api_failure",
                    "error_message": f"Escalation failed: {exc}",
                    "retry_count": max_retries,
                    "recovery_action": "bounded_retry_exhausted",
                    "recovery_result": "failed",
                    "recovery_duration_ms": 0.0,
                })
                termination_reason = f"escalation_failed: {exc}"

        total_latency_ms = round((time.perf_counter() - overall_start) * 1000.0, 2)
        final_answer = gen_result.get("text", "Execution terminated due to budget constraints before generation.")
        is_live = bool(gen_result.get("is_live", False)) and bool(mm_result.get("is_live", True))

        # Persist to MongoDB
        termination_reason = "budget_exhausted" if budget.exhausted and not gen_result else termination_reason
        error_message = ""
        if dag.nodes.get("generator") and dag.nodes["generator"].status == "failed":
            error_message = dag.nodes["generator"].error_details
            termination_reason = f"failed: {error_message}"
        exec_status = "failed" if (dag.nodes.get("generator") and dag.nodes["generator"].status == "failed") else "completed"

        components_used = [
            n.node_id for n in dag.nodes.values()
            if n.node_id in ("rag", "tool", "multimodal", "verifier", "escalation_advanced") and n.status in ("completed", "escalated")
        ]

        # Reflect runtime failures in candidate evaluations & decision breakdown
        failed_nodes = [n for n in dag.nodes.values() if n.status == "failed"]
        if failed_nodes:
            failed_ids = {n.node_id for n in failed_nodes}
            for cand in plan.candidate_evaluations:
                if cand.decision_label == "Selected" and (
                    (cand.category == "model" and "generator" in failed_ids)
                    or (cand.candidate_id == "pathway_rag" and "rag" in failed_ids)
                    or (cand.candidate_id == "pathway_tool" and "tool" in failed_ids)
                    or (cand.candidate_id == "pathway_verifier" and "verifier" in failed_ids)
                ):
                    cand.decision_label = "Failed"
                    err_txt = next((n.error_details for n in failed_nodes if n.error_details), "Execution step failed.")
                    cand.reasons.append(f"Runtime failure: {err_txt}")

        plan.decision_breakdown.extend([
            {
                "step": 8,
                "stage": "Execution completed",
                "status": exec_status,
                "detail": (
                    f"Executed {len(dag.nodes)} nodes ({len(failed_nodes)} failed); model={plan.selected_model}, "
                    f"latency={total_latency_ms} ms, tokens={budget.consumed_tokens}."
                ),
            },
            {
                "step": 9,
                "stage": "Confidence evaluated",
                "status": "completed",
                "detail": (
                    f"Heuristic score={confidence.confidence_score}/100 (threshold={thresholds.accept_threshold}, "
                    f"status={confidence.verification_status})."
                ),
            },
            {
                "step": 10,
                "stage": "Verification and escalation",
                "status": "escalated" if escalation_ctrl.history else ("completed" if "verifier" in dag.nodes else "skipped"),
                "detail": (
                    f"Escalated to {current_model} ({escalation_ctrl.history[0].previous_confidence} -> "
                    f"{escalation_ctrl.history[0].updated_confidence})."
                    if escalation_ctrl.history
                    else (verification_result.get("summary") or termination_reason)
                ),
            },
        ])

        await repository.save_execution_bundle(
            execution_doc={
                "execution_id": execution_id,
                "trace_id": trace_id,
                "query": sanitized_query,
                "modality": modality,
                "complexity_score": complexity.complexity_score,
                "complexity_level": complexity.complexity_level,
                "complexity_details": complexity.model_dump(),
                "selected_model": current_model,
                "routing_policy": plan.strategy,
                "components_used": components_used,
                "verification_result": verification_result,
                "final_answer": final_answer,
                "status": exec_status,
                "termination_reason": termination_reason,
                "total_latency_ms": total_latency_ms,
                "prompt_tokens": gen_result.get("input_tokens", 0),
                "completion_tokens": gen_result.get("output_tokens", 0),
                "total_tokens": budget.consumed_tokens,
                "estimated_cost_usd": budget.consumed_cost_usd,
                "confidence_score": confidence.confidence_score,
                "escalation_count": len(escalation_ctrl.history),
                "is_live_inference": is_live,
                "error_message": error_message,
            },
            graph_doc={
                "execution_id": execution_id,
                "planned_graph": planned_graph,
                "node_decisions": dag.node_decisions,
                "nodes": [n.model_dump() for n in dag.nodes.values()],
                "edges": [e.model_dump() for e in dag.edges],
            },
            routing_doc={
                "execution_id": execution_id,
                "query": sanitized_query,
                **plan.model_dump(),
            },
            confidence_doc={
                "execution_id": execution_id,
                **confidence.model_dump(),
            },
            budget_doc={
                "execution_id": execution_id,
                **budget.status().model_dump(),
            },
            escalations=[
                {"execution_id": execution_id, **esc.model_dump()}
                for esc in escalation_ctrl.history
            ],
            model_usage_doc={
                "execution_id": execution_id,
                "model_name": gen_result.get("model", current_model),
                "provider": gen_result.get("provider", "groq_simulated"),
                "input_tokens": gen_result.get("input_tokens", 0),
                "output_tokens": gen_result.get("output_tokens", 0),
                "total_tokens": gen_result.get("total_tokens", 0),
                "latency_ms": gen_result.get("latency_ms", 0.0),
                "estimated_cost_usd": gen_result.get("cost_usd", 0.0),
                "is_actual_usage": gen_result.get("is_actual_usage", False),
                "success": True,
            } if gen_result else None,
        )

        await event_bus.emit(
            execution_id=execution_id,
            event_type="execution_completed",
            source_node="mongodb",
            destination_node="response_aggregator",
            component_name="Response Aggregator",
            category="response",
            source_file="app/services/orchestrator.py",
            function_name="NeuroRouteOrchestrator.execute_query",
            call_type="mongodb",
            input_summary=f"model={current_model}, tokens={budget.consumed_tokens}",
            output_summary=f"termination={termination_reason}",
            duration_ms=total_latency_ms,
            model_id=current_model,
            token_usage={"total_tokens": budget.consumed_tokens},
        )

        return QueryResponse(
            execution_id=execution_id,
            trace_id=trace_id,
            query=sanitized_query,
            modality=modality,
            complexity=complexity,
            routing_plan=plan,
            planned_graph=planned_graph,
            node_decisions=dag.node_decisions,
            graph_nodes=list(dag.nodes.values()),
            graph_edges=dag.edges,
            confidence=confidence,
            verification_result=verification_result,
            escalation_history=escalation_ctrl.history,
            budget_status=budget.status(),
            retrieved_chunks=retrieved_chunks,
            tool_outputs=tool_outputs,
            final_answer=final_answer,
            total_latency_ms=total_latency_ms,
            total_tokens=budget.consumed_tokens,
            estimated_cost_usd=budget.consumed_cost_usd,
            termination_reason=termination_reason,
            is_live_inference=is_live,
        )


async def _async_val(val: dict) -> dict:
    return val
