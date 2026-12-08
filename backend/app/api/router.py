import asyncio
import json
import os
import time
import uuid
from collections import OrderedDict
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Body, File, HTTPException, UploadFile
from fastapi.responses import StreamingResponse

from app.core.config import get_settings
from app.database.mongodb import mongo_manager
from app.database.repository import repository
from app.schemas.api_schemas import QueryRequest, QueryResponse
from app.services.benchmarking.runner import BenchmarkRunner
from app.services.monitoring.event_bus import event_bus
from app.services.orchestrator import NeuroRouteOrchestrator
from app.services.retrieval.rag_engine import HybridRAGEngine
from app.services.routing.policy_engine import POLICY_PRESETS, get_model_registry

rag_engine = HybridRAGEngine()
orchestrator = NeuroRouteOrchestrator(rag_engine=rag_engine)
benchmark_runner = BenchmarkRunner()

api_router = APIRouter(prefix="/api/v1")


@api_router.post("/query", response_model=QueryResponse)
async def run_query(req: QueryRequest):
    settings = get_settings()
    try:
        return await asyncio.wait_for(
            orchestrator.execute_query(req),
            timeout=settings.request_timeout_seconds,
        )
    except asyncio.TimeoutError as exc:
        raise HTTPException(status_code=504, detail="Execution timed out") from exc


_ASYNC_RESULTS: OrderedDict[str, QueryResponse] = OrderedDict()
_MAX_ASYNC_RESULTS = 200


@api_router.post("/query/start")
async def start_query_async(req: QueryRequest):
    execution_id = f"exec_{uuid.uuid4().hex[:12]}"
    await repository.create_initial_execution({
        "execution_id": execution_id,
        "trace_id": "",
        "query": req.query[:500],
        "modality": req.modality or "text",
        "complexity_score": 0.0,
        "complexity_level": "PENDING",
        "selected_model": "pending...",
        "routing_policy": req.policy_preset,
        "components_used": [],
        "final_answer": "",
        "status": "pending",
        "termination_reason": "queued",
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

    async def _run():
        settings = get_settings()
        try:
            res = await asyncio.wait_for(
                orchestrator.execute_query(req, execution_id=execution_id),
                timeout=settings.request_timeout_seconds,
            )
            _ASYNC_RESULTS[execution_id] = res
            while len(_ASYNC_RESULTS) > _MAX_ASYNC_RESULTS:
                _ASYNC_RESULTS.popitem(last=False)
        except Exception as exc:
            err_msg = "Execution timed out" if isinstance(exc, asyncio.TimeoutError) else str(exc)
            await repository.save_execution_bundle(
                execution_doc={
                    "execution_id": execution_id,
                    "query": req.query[:500],
                    "status": "failed",
                    "termination_reason": f"failed: {err_msg}",
                    "error_message": err_msg,
                },
                graph_doc={"execution_id": execution_id, "nodes": [], "edges": []},
                routing_doc={"execution_id": execution_id},
                confidence_doc={"execution_id": execution_id},
                budget_doc={"execution_id": execution_id},
                escalations=[],
                model_usage_doc=None,
            )
            await event_bus.emit(
                execution_id=execution_id,
                event_type="execution_terminated",
                source_node="orchestrator",
                destination_node="response_aggregator",
                component_name="Orchestrator Service",
                category="backend",
                source_file="app/services/orchestrator.py",
                function_name="NeuroRouteOrchestrator.execute_query",
                status="failed",
                error=err_msg,
            )

    asyncio.create_task(_run())
    return {"execution_id": execution_id, "stream_url": f"/api/v1/executions/{execution_id}/events/stream"}


@api_router.get("/executions/{execution_id}/result")
async def get_async_result(execution_id: str):
    if execution_id in _ASYNC_RESULTS:
        return _ASYNC_RESULTS[execution_id]
    detail = await repository.get_execution_detail(execution_id)
    if not detail:
        raise HTTPException(status_code=404, detail="Result not ready or not found")
    return detail


@api_router.post("/query/stream")
async def stream_query(req: QueryRequest):
    comp = orchestrator.complexity_estimator.estimate(req.query, has_documents=bool(req.document_ids))
    plan = orchestrator.routing_engine.plan(comp, budget=req.budget)

    async def _gen():
        async for token in orchestrator.model_provider.stream_generate(plan.selected_model, req.query):
            yield token

    return StreamingResponse(_gen(), media_type="text/plain")


@api_router.get("/executions")
async def list_executions(limit: int = 50, offset: int = 0, search: str = "", model: str = "", status: str = "", complexity: str = ""):
    return await repository.list_executions(limit=limit, offset=offset, search=search, model=model, status=status, complexity=complexity)


@api_router.delete("/executions/{execution_id}")
async def delete_execution(execution_id: str):
    deleted = await repository.delete_execution(execution_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Execution not found")
    return {"deleted": execution_id}


@api_router.get("/executions/{execution_id}")
async def get_execution(execution_id: str):
    detail = await repository.get_execution_detail(execution_id)
    if not detail:
        raise HTTPException(status_code=404, detail="Execution not found")
    return detail


@api_router.get("/executions/{execution_id}/graph")
async def get_execution_graph(execution_id: str):
    detail = await repository.get_execution_detail(execution_id)
    if not detail:
        raise HTTPException(status_code=404, detail="Execution not found")
    return {"nodes": detail["nodes"], "edges": detail["edges"]}


@api_router.get("/executions/{execution_id}/trace")
async def get_execution_trace(execution_id: str):
    detail = await repository.get_execution_detail(execution_id)
    if not detail:
        raise HTTPException(status_code=404, detail="Execution not found")
    return {"execution_id": execution_id, "trace": detail["nodes"]}


@api_router.get("/executions/{execution_id}/events")
async def get_execution_events(execution_id: str):
    return await event_bus.get_events(execution_id)


@api_router.get("/executions/{execution_id}/events/stream")
async def stream_execution_events(execution_id: str):
    async def _sse():
        async for ev in event_bus.stream(execution_id):
            yield f"data: {json.dumps(ev, default=str)}\n\n"

    return StreamingResponse(_sse(), media_type="text/event-stream")


@api_router.post("/routing/plan")
async def plan_routing(req: QueryRequest):
    modality = orchestrator.multimodal_router.detect_modality(req.modality, req.image_base64, req.audio_base64)
    comp = orchestrator.complexity_estimator.estimate(req.query, modality=modality, has_documents=bool(req.document_ids))
    unavailable_models = [
        m["name"]
        for m in get_model_registry()
        if orchestrator.model_provider.circuit_breaker.is_open(f"groq:{m['name']}")
    ]
    plan = orchestrator.routing_engine.plan(
        comp,
        modality=modality,
        budget=req.budget,
        policy_preset=req.policy_preset,
        unavailable_models=unavailable_models,
    )
    return {"complexity": comp, "routing_plan": plan}


@api_router.get("/routing/policies")
async def get_routing_policies():
    return {
        "roles": ["FAST_MODEL", "ADVANCED_MODEL", "VERIFICATION_MODEL"],
        "presets": POLICY_PRESETS,
        "models": get_model_registry(),
        "default_thresholds": {"accept_threshold": 75.0, "verify_threshold": 55.0},
    }


@api_router.get("/routing/decisions")
async def list_routing_decisions(limit: int = 50):
    return await repository.list_routing_decisions(limit=limit)


@api_router.get("/reliability/events")
async def list_reliability_events(
    severity: str = "",
    component: str = "",
    event_type: str = "",
    execution_id: str = "",
    limit: int = 100,
):
    return await repository.list_recovery_events(
        severity=severity,
        component=component,
        event_type=event_type,
        execution_id=execution_id,
        limit=limit,
    )


@api_router.get("/models")
async def list_models():
    settings = get_settings()
    return [
        {**m, "live_credentials_configured": settings.has_groq}
        for m in get_model_registry()
    ]


@api_router.get("/models/health")
async def models_health():
    settings = get_settings()
    return {
        "status": "healthy",
        "providers": {
            "groq": "live" if settings.has_groq else "simulated_demo",
        },
        "database": {
            "mongodb": "connected" if mongo_manager.connected else f"fallback_local ({mongo_manager.last_error})",
        },
    }


@api_router.get("/analytics/overview")
async def analytics_overview():
    rows = await repository.list_executions(limit=500)
    usage_rows = await repository.list_model_usage()
    total = len(rows)
    if total == 0:
        return {
            "total_requests": 0,
            "avg_latency_ms": 0.0,
            "p95_latency_ms": 0.0,
            "total_cost_usd": 0.0,
            "avg_confidence": 0.0,
            "total_tokens": 0,
            "prompt_tokens": 0,
            "completion_tokens": 0,
            "total_model_calls": 0,
            "escalation_rate_pct": 0.0,
            "model_distribution": {},
            "complexity_distribution": {},
        }
    latencies = sorted(r["total_latency_ms"] for r in rows)
    p95_idx = min(total - 1, int(0.95 * total))
    model_dist: Dict[str, int] = {}
    comp_dist: Dict[str, int] = {}
    for r in rows:
        model_dist[r["selected_model"]] = model_dist.get(r["selected_model"], 0) + 1
        comp_dist[r["complexity_level"]] = comp_dist.get(r["complexity_level"], 0) + 1
    return {
        "total_requests": total,
        "avg_latency_ms": round(sum(latencies) / total, 2),
        "p95_latency_ms": round(latencies[p95_idx], 2),
        "total_cost_usd": round(sum(r["estimated_cost_usd"] for r in rows), 6),
        "avg_confidence": round(sum(r["confidence_score"] for r in rows) / total, 2),
        "total_tokens": sum(r["total_tokens"] for r in rows),
        "prompt_tokens": sum(u.get("input_tokens", 0) for u in usage_rows),
        "completion_tokens": sum(u.get("output_tokens", 0) for u in usage_rows),
        "total_model_calls": len(usage_rows),
        "escalation_rate_pct": round((sum(1 for r in rows if r["escalation_count"] > 0) / total) * 100.0, 2),
        "model_distribution": model_dist,
        "complexity_distribution": comp_dist,
    }


@api_router.get("/analytics/models")
async def analytics_models():
    rows = await repository.list_model_usage()
    stats: Dict[str, Dict[str, Any]] = {}
    for r in rows:
        m = r["model_name"]
        b = stats.setdefault(m, {"model": m, "calls": 0, "tokens": 0, "cost_usd": 0.0, "total_latency_ms": 0.0})
        b["calls"] += 1
        b["tokens"] += r["total_tokens"]
        b["cost_usd"] = round(b["cost_usd"] + r["estimated_cost_usd"], 6)
        b["total_latency_ms"] += r["latency_ms"]
    return [
        {**v, "avg_latency_ms": round(v["total_latency_ms"] / max(1, v["calls"]), 2)}
        for v in stats.values()
    ]


@api_router.get("/analytics/performance")
async def analytics_performance():
    rows = await repository.list_executions(limit=30)
    return [
        {"id": r["execution_id"], "latency_ms": r["total_latency_ms"], "complexity": r["complexity_level"], "confidence": r["confidence_score"]}
        for r in reversed(rows)
    ]


@api_router.get("/analytics/cost")
async def analytics_cost():
    rows = await repository.list_executions(limit=30)
    return [
        {"id": r["execution_id"], "cost_usd": r["estimated_cost_usd"], "tokens": r["total_tokens"], "model": r["selected_model"]}
        for r in reversed(rows)
    ]


@api_router.post("/documents/upload")
async def upload_document(file: UploadFile = File(...)):
    settings = get_settings()
    filename = file.filename or "upload.txt"
    ext = os.path.splitext(filename)[1].lower()
    allowed_exts = {".txt", ".md", ".csv", ".json", ".pdf", ".docx"}
    if ext not in allowed_exts:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file format '{ext}'. Supported formats: {', '.join(sorted(allowed_exts))}.",
        )
    content = await file.read()
    if len(content) > settings.max_upload_size_mb * 1024 * 1024:
        raise HTTPException(status_code=413, detail="File exceeds maximum upload size")
    doc_id = f"doc_{uuid.uuid4().hex[:10]}"
    text = rag_engine.extract_text(filename, content)
    if not text.strip():
        raise HTTPException(status_code=400, detail="Document contains no extractable text.")
    chunks = rag_engine.index_document(doc_id, filename, text)
    if not chunks:
        raise HTTPException(status_code=400, detail="Document produced 0 searchable passages.")
    doc_record = {
        "document_id": doc_id,
        "filename": filename,
        "file_type": ext.lstrip(".") or "txt",
        "size_bytes": len(content),
        "chunk_count": len(chunks),
        "status": "indexed",
    }
    chunk_records = [
        {"chunk_id": c["id"], "document_id": doc_id, "chunk_index": c["chunk_index"], "content": c["content"], "filename": c["filename"]}
        for c in chunks
    ]
    await repository.save_document(doc_record, chunk_records)
    return doc_record


@api_router.get("/documents")
async def list_documents():
    return await repository.list_documents()


@api_router.post("/documents/seed-demo")
async def seed_demo_documents():
    """Indexes two real authentication architecture documents for Scenario 3 Demo Mode."""
    existing = await repository.list_documents()
    if any(d.get("filename") == "oauth2_jwt_architecture.txt" for d in existing) and rag_engine.chunks:
        return {"seeded": False, "message": "Demo documents already indexed.", "documents": existing[:2]}

    samples = [
        (
            "oauth2_jwt_architecture.txt",
            "OAuth 2.0 and JWT Authentication Architecture: Services issue short-lived RS256 signed JSON Web Tokens (JWTs) with 15-minute expiration, tenant_id claims, and JWKS public key rotation. Refresh tokens are stored in HttpOnly cookies and rotated on use. Stateless validation enables sub-millisecond verification at the API gateway without database lookups.",
        ),
        (
            "mtls_service_mesh_security.txt",
            "Mutual TLS (mTLS) Service-to-Service Authentication: Internal microservices authenticate using X.509 client certificates issued by an internal SPIFFE/SPIRE Certificate Authority with 24-hour automatic rotation. Unlike bearer JWTs, mTLS binds identity to the transport layer TLS handshake, preventing token replay across compromised hosts.",
        ),
    ]
    created = []
    for fname, content in samples:
        doc_id = f"doc_{uuid.uuid4().hex[:10]}"
        chunks = rag_engine.index_document(doc_id, fname, content)
        doc_rec = {
            "document_id": doc_id,
            "filename": fname,
            "file_type": "txt",
            "size_bytes": len(content.encode("utf-8")),
            "chunk_count": len(chunks),
            "status": "indexed",
        }
        chunk_recs = [
            {"chunk_id": c["id"], "document_id": doc_id, "chunk_index": c["chunk_index"], "content": c["content"], "filename": c["filename"]}
            for c in chunks
        ]
        await repository.save_document(doc_rec, chunk_recs)
        created.append(doc_rec)
    return {"seeded": True, "documents": created}


@api_router.delete("/documents/{document_id}")
async def delete_document(document_id: str):
    rag_engine.remove_document(document_id)
    await repository.delete_document(document_id)
    return {"deleted": document_id}


@api_router.post("/rag/query")
async def rag_query_inspect(payload: Dict[str, Any] = Body(...)):
    query = payload.get("query", "")
    top_k = int(payload.get("top_k", 4))
    doc_ids = payload.get("document_ids") or None
    t0 = time.perf_counter()
    hits = rag_engine.retrieve(query, top_k=top_k, document_ids=doc_ids)
    dur_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    return {
        "query": query,
        "pipeline_stages": [
            "Query Processing",
            "TF-IDF Cosine Retrieval",
            "BM25 Keyword Search",
            "Reciprocal Rank Fusion (RRF)",
            "Context Selection",
        ],
        "semantic_embeddings_available": False,
        "retrieval_duration_ms": dur_ms,
        "total_indexed_chunks": len(rag_engine.chunks),
        "selected_chunks": hits,
    }


@api_router.post("/rag/evaluate")
async def evaluate_rag(payload: Dict[str, Any] = Body(...)):
    eval_cases = payload.get("cases", [])
    k = int(payload.get("k", 3))
    res = rag_engine.evaluate_retrieval(eval_cases, k=k)
    eval_doc = {"evaluation_id": f"rageval_{uuid.uuid4().hex[:10]}", **res}
    await repository.save_rag_evaluation(eval_doc)
    return eval_doc


@api_router.get("/rag/evaluations")
async def list_rag_evaluations(limit: int = 20):
    return await repository.list_rag_evaluations(limit=limit)


@api_router.post("/benchmarks/run")
async def run_benchmark(limit: int = 8, payload: Optional[Dict[str, Any]] = Body(default=None)):
    custom_prompts = (payload or {}).get("custom_prompts")
    repeats = int((payload or {}).get("repeats", 1))
    req_limit = int((payload or {}).get("limit", limit))
    policy_preset = (payload or {}).get("policy_preset", "balanced")
    return await benchmark_runner.run(
        limit=req_limit,
        custom_prompts=custom_prompts,
        repeats=repeats,
        policy_preset=policy_preset,
    )


@api_router.post("/system/reconnect-db")
async def reconnect_database():
    await mongo_manager.connect()
    if mongo_manager.connected:
        chunks = await repository.list_document_chunks()
        if chunks:
            rag_engine.load_chunks(chunks)
    return {
        "mongodb_connected": mongo_manager.connected,
        "persistence_mode": "mongodb" if mongo_manager.connected else "local_fallback",
        "last_error": mongo_manager.last_error,
    }


@api_router.get("/benchmarks")
async def list_benchmarks():
    rows = await repository.list_benchmarks()
    return [{"benchmark_id": r["benchmark_id"], "summary_json": r} for r in rows]


@api_router.get("/benchmarks/{benchmark_id}")
async def get_benchmark(benchmark_id: str):
    row = await repository.get_benchmark(benchmark_id)
    if not row:
        raise HTTPException(status_code=404, detail="Benchmark not found")
    return row


@api_router.get("/config")
async def get_config():
    settings = get_settings()
    stored = await repository.get_settings()
    return {
        "database": {
            "type": "mongodb",
            "connected": mongo_manager.connected,
            "database_name": settings.mongodb_database,
        },
        "providers": {
            "groq_configured": settings.has_groq,
        },
        "models": {
            "fast_model": settings.groq_fast_model,
            "advanced_model": settings.groq_advanced_model,
            "verification_model": settings.groq_verification_model,
        },
        "custom_config": stored,
    }


@api_router.put("/config")
async def update_config(payload: Dict[str, Any]):
    await repository.update_settings(payload)
    return {"updated": list(payload.keys())}


@api_router.post("/multimodal/image")
async def multimodal_image(req: QueryRequest):
    req.modality = "image"
    return await orchestrator.execute_query(req)


@api_router.post("/multimodal/audio")
async def multimodal_audio(req: QueryRequest):
    req.modality = "audio"
    return await orchestrator.execute_query(req)


@api_router.get("/compliance")
async def get_compliance():
    return [
        {"id": "REQ-01", "requirement": "Complexity estimation", "status": "Implemented", "supporting_evidence": "Rule heuristics combined with ML classification across Easy, Medium, and Complex tiers."},
        {"id": "REQ-02", "requirement": "Dynamic model selection", "status": "Implemented", "supporting_evidence": "Selects fast vs advanced models across 4 policies with rejected alternatives logged."},
        {"id": "REQ-03", "requirement": "Dynamic graph generation", "status": "Implemented", "supporting_evidence": "Generates distinct planned and actual execution graphs with per-node inclusion reasons."},
        {"id": "REQ-04", "requirement": "Retrieval decision", "status": "Implemented", "supporting_evidence": "Conditional BM25 + Cosine RRF hybrid retrieval with Recall@K and MRR evaluation."},
        {"id": "REQ-05", "requirement": "Tool decision", "status": "Implemented", "supporting_evidence": "Conditional AST calculator, percentage, unit conversion, and CAGR tools."},
        {"id": "REQ-06", "requirement": "Vision/audio processing decision", "status": "Partial", "supporting_evidence": "Detects text, image, and audio modalities; live Whisper audio supported, vision simulated."},
        {"id": "REQ-07", "requirement": "Confidence estimation", "status": "Implemented", "supporting_evidence": "Multi-signal heuristic confidence scoring with transparent breakdown and thresholds."},
        {"id": "REQ-08", "requirement": "Verification", "status": "Implemented", "supporting_evidence": "Deterministic grounding checks combined with live verifier model judgment."},
        {"id": "REQ-09", "requirement": "Automatic escalation", "status": "Implemented", "supporting_evidence": "Escalates low-confidence fast-model responses to the advanced model and records confidence delta."},
        {"id": "REQ-10", "requirement": "Budget allocation", "status": "Implemented", "supporting_evidence": "Enforces execution time, model call, token, cost, and escalation budgets."},
        {"id": "REQ-11", "requirement": "Cost and latency tracking", "status": "Implemented", "supporting_evidence": "Measured execution latencies and provider token counts with configured pricing estimates."},
        {"id": "REQ-12", "requirement": "Automatic termination", "status": "Implemented", "supporting_evidence": "Terminates cleanly on confidence acceptance, budget exhaustion, security block, or max capability."},
        {"id": "REQ-13", "requirement": "Baseline versus adaptive benchmarking", "status": "Implemented", "supporting_evidence": "Executes identical prompts through fixed advanced baseline vs adaptive NeuroRoute."},
        {"id": "REQ-14", "requirement": "Measurable improvement", "status": "Implemented", "supporting_evidence": "Computes latency difference %, token difference %, and quality delta from actual runs."},
    ]
