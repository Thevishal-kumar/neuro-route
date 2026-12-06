import asyncio
import time
from typing import Any, Awaitable, Callable, Dict, List, Optional
from app.schemas.api_schemas import GraphEdgeSchema, GraphNodeSchema, RoutingPlan


class ExecutionDAG:
    """Dynamic Directed Acyclic Graph for AI inference orchestration."""

    def __init__(self) -> None:
        self.nodes: Dict[str, GraphNodeSchema] = {}
        self.edges: List[GraphEdgeSchema] = []
        self.node_decisions: List[Dict[str, Any]] = []
        self._handlers: Dict[str, Callable[[], Awaitable[dict]]] = {}

    def add_node(
        self,
        node_id: str,
        component_name: str,
        component_type: str,
        dependency_ids: Optional[List[str]] = None,
        handler: Optional[Callable[[], Awaitable[dict]]] = None,
        input_ref: str = "",
        condition_label: str = "",
    ) -> None:
        deps = dependency_ids or []
        self.nodes[node_id] = GraphNodeSchema(
            node_id=node_id,
            component_name=component_name,
            component_type=component_type,
            status="pending",
            dependency_ids=deps,
            input_ref=input_ref,
        )
        for dep in deps:
            self.edges.append(GraphEdgeSchema(source_node=dep, target_node=node_id, condition_label=condition_label))
        if handler:
            self._handlers[node_id] = handler

    def mark_skipped(self, node_id: str, reason: str = "") -> None:
        if node_id in self.nodes:
            self.nodes[node_id].status = "skipped"
            self.nodes[node_id].output_ref = reason
        self.node_decisions.append({
            "node_id": node_id,
            "decision": "SKIPPED",
            "reason": reason or "Skipped during runtime execution.",
        })

    async def execute_node(self, node_id: str) -> dict:
        node = self.nodes[node_id]
        node.status = "running"
        start = time.perf_counter()
        try:
            handler = self._handlers.get(node_id)
            result = await handler() if handler else {}
            elapsed_ms = round((time.perf_counter() - start) * 1000.0, 2)
            node.latency_ms = result.get("latency_ms", elapsed_ms)
            node.tokens = result.get("tokens", 0)
            node.estimated_cost_usd = result.get("cost_usd", 0.0)
            if node.status == "running":
                node.output_ref = str(result.get("summary", "completed"))[:300]
                node.status = "completed"
            return result
        except Exception as exc:
            elapsed_ms = round((time.perf_counter() - start) * 1000.0, 2)
            node.latency_ms = elapsed_ms
            node.status = "failed"
            node.error_details = str(exc)
            return {"error": str(exc)}

    async def run_ready_nodes(self, max_parallel: int = 3) -> None:
        """Executes all pending nodes whose dependencies are completed/skipped, respecting topological order."""
        while True:
            ready = [
                nid
                for nid, n in self.nodes.items()
                if n.status == "pending"
                and all(
                    self.nodes[d].status in ("completed", "skipped")
                    for d in n.dependency_ids
                    if d in self.nodes
                )
            ]
            if not ready:
                break
            batch = ready[:max_parallel]
            await asyncio.gather(*(self.execute_node(nid) for nid in batch))

    def snapshot_plan(self) -> Dict[str, Any]:
        return {
            "nodes": [n.model_dump() for n in self.nodes.values()],
            "edges": [e.model_dump() for e in self.edges],
        }

    @classmethod
    def build_initial_plan(cls, plan: RoutingPlan, modality: str) -> "ExecutionDAG":
        dag = cls()
        dag.add_node("input_norm", "Input Normalization", "input", [], input_ref=f"modality={modality}")
        dag.add_node("complexity", "Complexity Estimator", "complexity", ["input_norm"])
        dag.add_node("router", "Adaptive Routing Policy", "routing", ["complexity"])

        dag.node_decisions.append({"node_id": "input_norm", "decision": "INCLUDED", "reason": f"Normalize {modality} input."})
        dag.node_decisions.append({"node_id": "complexity", "decision": "INCLUDED", "reason": "Estimate query complexity & requirements."})
        dag.node_decisions.append({"node_id": "router", "decision": "INCLUDED", "reason": "Select optimal model and execution branches."})

        prev_for_gen = ["router"]
        if plan.multimodal_required:
            dag.add_node("multimodal", f"{modality.capitalize()} Adapter", "multimodal", ["router"], condition_label=f"modality={modality}")
            prev_for_gen.append("multimodal")
            dag.node_decisions.append({"node_id": "multimodal", "decision": "INCLUDED", "reason": f"Non-text modality '{modality}' detected."})
        else:
            dag.node_decisions.append({"node_id": "multimodal", "decision": "EXCLUDED", "reason": "Text-only input; multimodal processing unnecessary."})

        if plan.retrieval_required:
            dag.add_node("rag", "Hybrid RAG Engine", "retrieval", ["router"], condition_label="retrieval_required=true")
            prev_for_gen.append("rag")
            dag.node_decisions.append({"node_id": "rag", "decision": "INCLUDED", "reason": "Document grounding required by query or selected documents."})
        else:
            dag.node_decisions.append({"node_id": "rag", "decision": "EXCLUDED", "reason": "Query does not require external document retrieval."})

        if plan.tool_required:
            dag.add_node("tool", "Tool Execution Engine", "tool", ["router"], condition_label="tool_required=true")
            prev_for_gen.append("tool")
            dag.node_decisions.append({"node_id": "tool", "decision": "INCLUDED", "reason": "Deterministic math/financial calculation detected."})
        else:
            dag.node_decisions.append({"node_id": "tool", "decision": "EXCLUDED", "reason": "No mathematical or deterministic tool computation needed."})

        dag.add_node("generator", f"Inference ({plan.selected_model})", "inference", prev_for_gen, condition_label=f"model={plan.selected_model}")
        dag.node_decisions.append({"node_id": "generator", "decision": "INCLUDED", "reason": f"Selected {plan.selected_model} ({plan.model_tier})."})

        dag.add_node("confidence", "Confidence Engine", "confidence", ["generator"])
        dag.node_decisions.append({"node_id": "confidence", "decision": "INCLUDED", "reason": "Evaluate answer relevance, completeness, evidence, and consistency."})

        if plan.verification_required:
            dag.add_node("verifier", "Independent Verifier", "verification", ["confidence"], condition_label="verification_required=true")
            dag.node_decisions.append({"node_id": "verifier", "decision": "INCLUDED", "reason": "High complexity, RAG grounding, or quality policy requires verification."})
        else:
            dag.node_decisions.append({"node_id": "verifier", "decision": "EXCLUDED", "reason": "Low-risk/easy query; verification skipped to minimize latency and cost."})

        return dag
