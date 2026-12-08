import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional
from pymongo import DESCENDING
from app.database.mongodb import mongo_manager

_DEFAULT_FALLBACK_PATH = Path(__file__).resolve().parents[2] / "data" / "local_fallback_store.json"


def _utc_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class NeuroRouteRepository:
    """Async MongoDB repository layer with persistent local-disk fallback if DB is offline."""

    def __init__(self, fallback_path: Optional[Path] = None) -> None:
        self._fallback_path: Path = fallback_path or _DEFAULT_FALLBACK_PATH
        self._mem_executions: List[Dict[str, Any]] = []
        self._mem_graphs: Dict[str, Dict[str, Any]] = {}
        self._mem_events: Dict[str, List[Dict[str, Any]]] = {}
        self._mem_model_usage: List[Dict[str, Any]] = []
        self._mem_docs: Dict[str, Dict[str, Any]] = {}
        self._mem_doc_chunks: List[Dict[str, Any]] = []
        self._mem_benchmarks: List[Dict[str, Any]] = []
        self._mem_rag_evals: List[Dict[str, Any]] = []
        self._mem_recovery: List[Dict[str, Any]] = []
        self._mem_settings: Dict[str, Any] = {}

    def _disk_fallback_enabled(self) -> bool:
        return "pytest" not in sys.modules or self._fallback_path != _DEFAULT_FALLBACK_PATH

    def load_local_fallback(self) -> None:
        if not self._disk_fallback_enabled() or not self._fallback_path.exists():
            return
        try:
            payload = json.loads(self._fallback_path.read_text(encoding="utf-8"))
        except Exception:
            return
        self._mem_executions = list(payload.get("executions", []))
        self._mem_graphs = dict(payload.get("graphs", {}))
        self._mem_events = dict(payload.get("events", {}))
        self._mem_model_usage = list(payload.get("model_usage", []))
        self._mem_docs = dict(payload.get("docs", {}))
        self._mem_doc_chunks = list(payload.get("doc_chunks", []))
        self._mem_benchmarks = list(payload.get("benchmarks", []))
        self._mem_rag_evals = list(payload.get("rag_evals", []))
        self._mem_recovery = list(payload.get("recovery", []))
        self._mem_settings = dict(payload.get("settings", {}))

    def _save_local_fallback(self) -> None:
        if not self._disk_fallback_enabled():
            return
        try:
            self._fallback_path.parent.mkdir(parents=True, exist_ok=True)
            tmp_path = self._fallback_path.with_suffix(".tmp")
            payload = {
                "executions": self._mem_executions,
                "graphs": self._mem_graphs,
                "events": self._mem_events,
                "model_usage": self._mem_model_usage,
                "docs": self._mem_docs,
                "doc_chunks": self._mem_doc_chunks,
                "benchmarks": self._mem_benchmarks,
                "rag_evals": self._mem_rag_evals,
                "recovery": self._mem_recovery,
                "settings": self._mem_settings,
            }
            tmp_path.write_text(json.dumps(payload, default=str), encoding="utf-8")
            os.replace(tmp_path, self._fallback_path)
        except Exception:
            pass

    @property
    def _db(self):
        return mongo_manager.db if mongo_manager.connected else None

    async def create_initial_execution(self, execution_doc: Dict[str, Any]) -> None:
        execution_doc.setdefault("created_at", _utc_iso())
        if self._db is not None:
            try:
                await self._db.executions.update_one(
                    {"execution_id": execution_doc["execution_id"]},
                    {"$setOnInsert": dict(execution_doc)},
                    upsert=True,
                )
                return
            except Exception:
                pass
        if not any(r["execution_id"] == execution_doc["execution_id"] for r in self._mem_executions):
            self._mem_executions.insert(0, dict(execution_doc))
            self._save_local_fallback()

    async def save_execution_bundle(
        self,
        execution_doc: Dict[str, Any],
        graph_doc: Dict[str, Any],
        routing_doc: Dict[str, Any],
        confidence_doc: Dict[str, Any],
        budget_doc: Dict[str, Any],
        escalations: List[Dict[str, Any]],
        model_usage_doc: Optional[Dict[str, Any]],
    ) -> None:
        now_iso = _utc_iso()
        execution_doc.setdefault("created_at", now_iso)
        routing_doc.setdefault("timestamp", execution_doc["created_at"])
        eid = execution_doc["execution_id"]
        if self._db is not None:
            await self._db.executions.update_one(
                {"execution_id": eid}, {"$set": dict(execution_doc)}, upsert=True
            )
            await self._db.execution_graphs.update_one(
                {"execution_id": eid}, {"$set": dict(graph_doc)}, upsert=True
            )
            await self._db.routing_decisions.update_one(
                {"execution_id": eid}, {"$set": dict(routing_doc)}, upsert=True
            )
            await self._db.confidence_evaluations.update_one(
                {"execution_id": eid}, {"$set": dict(confidence_doc)}, upsert=True
            )
            await self._db.computational_budgets.update_one(
                {"execution_id": eid}, {"$set": dict(budget_doc)}, upsert=True
            )
            if escalations:
                await self._db.escalation_events.delete_many({"execution_id": eid})
                await self._db.escalation_events.insert_many([dict(e) for e in escalations])
            if model_usage_doc:
                await self._db.model_usage.update_one(
                    {"execution_id": eid}, {"$set": dict(model_usage_doc)}, upsert=True
                )
        else:
            existing_idx = next((i for i, r in enumerate(self._mem_executions) if r["execution_id"] == eid), None)
            if existing_idx is not None:
                self._mem_executions[existing_idx] = dict(execution_doc)
            else:
                self._mem_executions.insert(0, dict(execution_doc))
            self._mem_graphs[eid] = {
                "execution": dict(execution_doc),
                "graph": dict(graph_doc),
                "routing": dict(routing_doc),
                "confidence": dict(confidence_doc),
                "budget": dict(budget_doc),
                "escalations": list(escalations),
            }
            if model_usage_doc:
                self._mem_model_usage = [m for m in self._mem_model_usage if m.get("execution_id") != eid]
                self._mem_model_usage.append(dict(model_usage_doc))
            self._save_local_fallback()

    async def list_executions(
        self,
        limit: int = 50,
        offset: int = 0,
        search: str = "",
        model: str = "",
        status: str = "",
        complexity: str = "",
    ) -> List[Dict[str, Any]]:
        if self._db is not None:
            query: Dict[str, Any] = {}
            if search:
                query["$or"] = [
                    {"execution_id": {"$regex": search, "$options": "i"}},
                    {"query": {"$regex": search, "$options": "i"}},
                ]
            if model:
                query["selected_model"] = model
            if status:
                query["status"] = status
            if complexity:
                query["complexity_level"] = complexity.upper()
            cursor = self._db.executions.find(query, {"_id": 0}).sort("created_at", DESCENDING).skip(offset).limit(limit)
            return await cursor.to_list(length=limit)
        rows = self._mem_executions
        if search:
            s = search.lower()
            rows = [r for r in rows if s in r["execution_id"].lower() or s in r["query"].lower()]
        if model:
            rows = [r for r in rows if r.get("selected_model") == model]
        if status:
            rows = [r for r in rows if r.get("status") == status]
        if complexity:
            rows = [r for r in rows if (r.get("complexity_level") or "").upper() == complexity.upper()]
        return rows[offset : offset + limit]

    async def get_execution_detail(self, execution_id: str) -> Optional[Dict[str, Any]]:
        if self._db is not None:
            ex = await self._db.executions.find_one({"execution_id": execution_id}, {"_id": 0})
            if not ex:
                return None
            graph = await self._db.execution_graphs.find_one({"execution_id": execution_id}, {"_id": 0})
            routing = await self._db.routing_decisions.find_one({"execution_id": execution_id}, {"_id": 0})
            conf = await self._db.confidence_evaluations.find_one({"execution_id": execution_id}, {"_id": 0})
            budget = await self._db.computational_budgets.find_one({"execution_id": execution_id}, {"_id": 0})
            esc = await self._db.escalation_events.find({"execution_id": execution_id}, {"_id": 0}).to_list(length=20)
            return {
                "execution": ex,
                "nodes": (graph or {}).get("nodes", []),
                "edges": (graph or {}).get("edges", []),
                "planned_graph": (graph or {}).get("planned_graph"),
                "node_decisions": (graph or {}).get("node_decisions", []),
                "routing": routing,
                "confidence": conf,
                "budget": budget,
                "escalations": esc,
            }
        bundle = self._mem_graphs.get(execution_id)
        if not bundle:
            ex_only = next((r for r in self._mem_executions if r["execution_id"] == execution_id), None)
            if not ex_only:
                return None
            return {"execution": ex_only, "nodes": [], "edges": [], "planned_graph": None, "node_decisions": [], "routing": None, "confidence": None, "budget": None, "escalations": []}
        return {
            "execution": bundle["execution"],
            "nodes": bundle["graph"].get("nodes", []),
            "edges": bundle["graph"].get("edges", []),
            "planned_graph": bundle["graph"].get("planned_graph"),
            "node_decisions": bundle["graph"].get("node_decisions", []),
            "routing": bundle["routing"],
            "confidence": bundle["confidence"],
            "budget": bundle["budget"],
            "escalations": bundle["escalations"],
        }

    async def delete_execution(self, execution_id: str) -> bool:
        if self._db is not None:
            res = await self._db.executions.delete_one({"execution_id": execution_id})
            await self._db.execution_graphs.delete_many({"execution_id": execution_id})
            await self._db.execution_events.delete_many({"execution_id": execution_id})
            await self._db.routing_decisions.delete_many({"execution_id": execution_id})
            await self._db.confidence_evaluations.delete_many({"execution_id": execution_id})
            await self._db.computational_budgets.delete_many({"execution_id": execution_id})
            await self._db.escalation_events.delete_many({"execution_id": execution_id})
            await self._db.model_usage.delete_many({"execution_id": execution_id})
            return res.deleted_count > 0
        before = len(self._mem_executions)
        self._mem_executions = [r for r in self._mem_executions if r["execution_id"] != execution_id]
        self._mem_graphs.pop(execution_id, None)
        self._mem_events.pop(execution_id, None)
        self._mem_model_usage = [m for m in self._mem_model_usage if m.get("execution_id") != execution_id]
        if len(self._mem_executions) < before:
            self._save_local_fallback()
        return len(self._mem_executions) < before

    async def list_model_usage(self) -> List[Dict[str, Any]]:
        if self._db is not None:
            return await self._db.model_usage.find({}, {"_id": 0}).to_list(length=1000)
        return self._mem_model_usage

    async def save_document(self, doc: Dict[str, Any], chunks: List[Dict[str, Any]]) -> None:
        doc.setdefault("created_at", _utc_iso())
        if self._db is not None:
            await self._db.documents.insert_one(dict(doc))
            if chunks:
                await self._db.document_chunks.insert_many([dict(c) for c in chunks])
        else:
            self._mem_docs[doc["document_id"]] = doc
            if chunks:
                self._mem_doc_chunks.extend([dict(c) for c in chunks])
            self._save_local_fallback()

    async def list_document_chunks(self) -> List[Dict[str, Any]]:
        if self._db is not None:
            return await self._db.document_chunks.find({}, {"_id": 0}).to_list(length=5000)
        return list(self._mem_doc_chunks)

    async def list_documents(self) -> List[Dict[str, Any]]:
        if self._db is not None:
            return await self._db.documents.find({}, {"_id": 0}).sort("created_at", DESCENDING).to_list(length=200)
        return list(self._mem_docs.values())

    async def delete_document(self, document_id: str) -> None:
        if self._db is not None:
            await self._db.documents.delete_one({"document_id": document_id})
            await self._db.document_chunks.delete_many({"document_id": document_id})
        else:
            self._mem_docs.pop(document_id, None)
            self._mem_doc_chunks = [c for c in self._mem_doc_chunks if c.get("document_id") != document_id]
            self._save_local_fallback()

    async def save_benchmark(self, summary: Dict[str, Any]) -> None:
        summary.setdefault("created_at", _utc_iso())
        if self._db is not None:
            await self._db.benchmarks.insert_one(dict(summary))
        else:
            self._mem_benchmarks.insert(0, summary)
            self._save_local_fallback()

    async def list_benchmarks(self) -> List[Dict[str, Any]]:
        if self._db is not None:
            return await self._db.benchmarks.find({}, {"_id": 0}).sort("created_at", DESCENDING).to_list(length=50)
        return self._mem_benchmarks

    async def get_benchmark(self, benchmark_id: str) -> Optional[Dict[str, Any]]:
        if self._db is not None:
            return await self._db.benchmarks.find_one({"benchmark_id": benchmark_id}, {"_id": 0})
        return next((b for b in self._mem_benchmarks if b.get("benchmark_id") == benchmark_id), None)

    async def get_settings(self) -> Dict[str, Any]:
        if self._db is not None:
            rows = await self._db.system_settings.find({}, {"_id": 0}).to_list(length=100)
            return {r["key"]: r["value"] for r in rows}
        return self._mem_settings

    async def update_settings(self, payload: Dict[str, Any]) -> None:
        if self._db is not None:
            for k, v in payload.items():
                await self._db.system_settings.update_one(
                    {"key": k}, {"$set": {"key": k, "value": v, "updated_at": _utc_iso()}}, upsert=True
                )
        else:
            self._mem_settings.update(payload)
            self._save_local_fallback()

    async def list_routing_decisions(self, limit: int = 50) -> List[Dict[str, Any]]:
        if self._db is not None:
            return (
                await self._db.routing_decisions.find({}, {"_id": 0})
                .sort([("timestamp", DESCENDING), ("_id", DESCENDING)])
                .limit(limit)
                .to_list(length=limit)
            )
        rows = [v["routing"] for v in self._mem_graphs.values() if v.get("routing")]
        return list(reversed(rows))[:limit]

    async def save_recovery_event(self, ev: Dict[str, Any]) -> None:
        ev.setdefault("timestamp", _utc_iso())
        if self._db is not None:
            try:
                await self._db.recovery_events.insert_one(dict(ev))
                return
            except Exception:
                pass
        self._mem_recovery.insert(0, ev)
        self._save_local_fallback()

    async def list_recovery_events(
        self,
        severity: str = "",
        component: str = "",
        event_type: str = "",
        execution_id: str = "",
        limit: int = 100,
    ) -> List[Dict[str, Any]]:
        if self._db is not None:
            q: Dict[str, Any] = {}
            if severity:
                q["severity"] = severity
            if component:
                q["component"] = component
            if event_type:
                q["event_type"] = event_type
            if execution_id:
                q["execution_id"] = execution_id
            return await self._db.recovery_events.find(q, {"_id": 0}).sort("timestamp", DESCENDING).limit(limit).to_list(length=limit)
        rows = self._mem_recovery
        if severity:
            rows = [r for r in rows if r.get("severity") == severity]
        if component:
            rows = [r for r in rows if r.get("component") == component]
        if event_type:
            rows = [r for r in rows if r.get("event_type") == event_type]
        if execution_id:
            rows = [r for r in rows if r.get("execution_id") == execution_id]
        return rows[:limit]

    async def save_rag_evaluation(self, eval_doc: Dict[str, Any]) -> None:
        eval_doc.setdefault("created_at", _utc_iso())
        if self._db is not None:
            await self._db.rag_evaluations.insert_one(dict(eval_doc))
        else:
            self._mem_rag_evals.insert(0, eval_doc)
            self._save_local_fallback()

    async def list_rag_evaluations(self, limit: int = 20) -> List[Dict[str, Any]]:
        if self._db is not None:
            return await self._db.rag_evaluations.find({}, {"_id": 0}).sort("created_at", DESCENDING).limit(limit).to_list(length=limit)
        return self._mem_rag_evals[:limit]

    def append_mem_event(self, execution_id: str, event: Dict[str, Any]) -> None:
        self._mem_events.setdefault(execution_id, []).append(event)
        if self._db is None:
            self._save_local_fallback()

    def get_mem_events(self, execution_id: str) -> List[Dict[str, Any]]:
        return list(self._mem_events.get(execution_id, []))


repository = NeuroRouteRepository()
