# Requirements Traceability Matrix (`SNH-AI-02`)

| ID | Original Problem / Requirement | Implemented Module | API Endpoint | Frontend Visualization | Test Case |
|---|---|---|---|---|---|
| REQ-01 | Dynamic model selection (which model should run?) | `app/services/routing/policy_engine.py` | `POST /api/v1/routing/plan` | Routing Intelligence (`/routing`) | `tests/test_routing.py` |
| REQ-02 | Conditional retrieval decision (whether RAG is necessary) | `app/services/complexity/estimator.py`, `app/services/retrieval/rag_engine.py` | `POST /api/v1/query`, `/api/v1/documents/*` | Playground & RAG Center (`/rag`) | `tests/test_rag.py` |
| REQ-03 | Multimodal routing (vision/audio processing when required) | `app/services/multimodal/router.py` | `POST /api/v1/multimodal/image`, `/audio` | Playground Modality Badge & Trace | `tests/test_multimodal.py` |
| REQ-04 | External tool invocation (calculator, safe Python, search) | `app/services/tools/executor.py` | `POST /api/v1/query` | Playground & Execution Graph | `tests/test_tools.py` |
| REQ-05 | Independent verification (whether another model should verify) | `app/services/verification/verifier.py` | `POST /api/v1/query` | Playground Verification Panel | `tests/test_confidence_verification.py` |
| REQ-06 | Computational budget allocation & enforcement | `app/services/budget/manager.py` | `POST /api/v1/query`, `GET/PUT /api/v1/config` | Playground Budget Bar & Config | `tests/test_budget.py` |
| REQ-07 | Stopping criteria & automatic escalation | `app/services/escalation/controller.py` | `POST /api/v1/query` | Playground Escalation History | `tests/test_escalation.py` |
| REQ-08 | Dynamic Model/Tool Graph Generation | `app/services/graph_engine/dag.py` | `GET /api/v1/executions/{id}/graph` | Live Execution Graph (`/graph`) | `tests/test_graph_engine.py` |
| REQ-09 | Confidence evaluation engine | `app/services/confidence/evaluator.py` | `POST /api/v1/query` | Playground Confidence Breakdown | `tests/test_confidence_verification.py` |
| REQ-10 | Cost, latency, and token observability | `app/services/monitoring/telemetry.py` | `GET /api/v1/analytics/*` | Overview & Model Analytics | `tests/test_api.py` |
| REQ-11 | Baseline vs NeuroRoute benchmarking (100+ queries) | `app/services/benchmarking/runner.py` | `POST /api/v1/benchmarks/run` | Benchmark Laboratory (`/benchmarks`) | `tests/test_benchmarking.py` |
| REQ-12 | Requirements Compliance & Traceability | `app/api/routes/compliance.py` | `GET /api/v1/compliance` | Requirements Compliance (`/compliance`) | `tests/test_api.py` |
