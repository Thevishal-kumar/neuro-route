# NeuroRoute

**Self-Optimizing AI Inference Orchestration System**

## 1. Project Overview

NeuroRoute is an adaptive AI inference backend and observability dashboard designed to solve a core inefficiency in LLM applications: routing every incoming prompt through one fixed model.

In a standard `Input -> Fixed Model -> Output` pipeline, simple factual questions pay the latency and token cost of a large reasoning model, while complex queries lack conditional retrieval, deterministic tools, and result verification.

NeuroRoute replaces that static path with per-request orchestration. For each query, it chooses the model tier and supporting tools needed, constructs a custom execution graph, enforces resource budgets at runtime, and verifies confidence before returning an answer.

## 2. How NeuroRoute Works

Every request submitted to `/api/v1/query` or `/api/v1/query/start` passes through eight stages inside `NeuroRouteOrchestrator`:

```
Input -> Complexity Analysis -> Candidate Evaluation -> Adaptive Routing
-> Dynamic Execution -> Confidence Check -> Verification/Escalation -> Final Response
```

```mermaid
flowchart TD
    A["User Input and Policy / Budget"] --> B["Security Guard: Redact Secrets and Check Injection"]
    B --> C["Hybrid Complexity Estimator: Heuristics + TF-IDF LogReg"]
    C --> D["Adaptive Routing Policy Engine"]
    D --> E["Build Planned ExecutionDAG"]
    E -->|"If retrieval needed"| F["Hybrid RAG: BM25 + TF-IDF Cosine RRF"]
    E -->|"If math or unit tool needed"| G["Safe Tool Executor: AST Math, CAGR, Units"]
    E -->|"If non-text modality"| H["Multimodal Adapter"]
    F --> I["Groq Model Inference"]
    G --> I
    H --> I
    E -->|"Direct fast path"| I
    I --> J["Heuristic Confidence Evaluator"]
    J -->|"If verification required"| K["Verifier: Deterministic Rules + LLM Judge"]
    J -->|"No verification needed"| L{"Confidence >= Accept Threshold?"}
    K --> L
    L -->|"Yes"| M["Persist Trace to MongoDB / Local Fallback"]
    L -->|"No and budget allows"| N["Escalate to Advanced Model"]
    N --> M
```

1. **Input Handling:** Sensitive patterns (`gsk_*`, `sk-*`, database credentials, Bearer tokens) are redacted from logs and prompts, and prompt-injection patterns are logged or blocked if strict mode is enabled.
2. **Complexity Analysis:** `HybridComplexityEstimator` scores the query from `0` to `100` (`EASY`, `MEDIUM`, `COMPLEX`) and detects retrieval, tool, or multimodal needs.
3. **Candidate Evaluation & Routing:** `AdaptiveRoutingPolicyEngine` evaluates model roles (`FAST_MODEL`, `ADVANCED_MODEL`, `VERIFICATION_MODEL`) against complexity, policy preset, and budget.
4. **Dynamic Execution:** `ExecutionDAG` builds a minimal graph, saves the planned snapshot, and runs ready nodes in parallel while streaming live Server-Sent Events (SSE).
5. **Confidence Check:** `ConfidenceEvaluator` scores relevance, completeness, evidence, and consistency against a configurable threshold.
6. **Verification & Escalation:** When required, `VerificationEngine` runs deterministic checks plus a JSON-mode verifier call. Low confidence triggers `EscalationController` to append an `escalation_advanced` node using the larger model if budget allows.
7. **Final Response:** Traces, planned vs. actual graphs, and token metrics persist to MongoDB (or `local_fallback_store.json` when offline).

## 3. How Model Selection Works

NeuroRoute chooses its pathway using four transparent rules rather than opaque heuristics:

- **Query Requirements:** A TF-IDF + Logistic Regression classifier combined with keyword and regex checks estimates task complexity and sets `retrieval_required`, `tool_required`, and `verification_required`.
- **Fast vs. Advanced Model:** Under `balanced` policy, `EASY` queries (score `< 35`) route to `openai/gpt-oss-20b` (`FAST_MODEL`), while `MEDIUM` and `COMPLEX` queries route to `openai/gpt-oss-120b` (`ADVANCED_MODEL`). Policies like `speed_priority` and `token_economy` bias non-complex tasks toward the fast model, whereas `quality_priority` enforces the advanced model and verification.
- **RAG and Tools:** Retrieval activates only when document IDs are attached or the query references uploaded documents; the deterministic tool node activates only when arithmetic, percentages, CAGR, or unit conversions are detected.
- **Budget Constraints & Rejections:** If `ADVANCED_MODEL` is targeted but `max_cost_usd < 0.002`, the router downgrades to `FAST_MODEL`. Every rejected or deferred model is logged in `rejected_alternatives` with a human-readable explanation.

**Example Pathway (`exec_6271e9d5a1ad`):**  
For *"What is object-oriented programming?"* under `balanced` policy, complexity evaluates to `24.1/100` (`EASY`, `retrieval=False`, `tool=False`). The router selects `openai/gpt-oss-20b`, rejects `openai/gpt-oss-120b` as unnecessary, defers verification, and skips RAG and tools—finishing live in `1,353.12 ms` using `311` tokens (`$0.000016` estimated cost) at `83.5/100` confidence.

## 4. Technology Stack

| Component | Technology Used | Responsibility |
|---|---|---|
| Backend API | Python 3.13, FastAPI, Uvicorn | Async orchestration endpoints, Pydantic validation, SSE event streaming |
| LLM Inference | Groq SDK (`openai/gpt-oss-20b`, `openai/gpt-oss-120b`, `whisper-large-v3-turbo`) | Fast vs. advanced text generation, JSON-mode verification, audio transcription |
| Persistence | MongoDB Atlas (`AsyncMongoClient`) + local JSON fallback | Stores executions, graphs, routing trees, documents, chunks, and benchmarks |
| ML & Retrieval | `scikit-learn`, `rank-bm25`, `pypdf`, `python-docx` | Complexity classification and BM25 + TF-IDF Cosine Reciprocal Rank Fusion (RRF) |
| Frontend UI | React 19, Vite 6, Tailwind CSS v4, Axios | 9-page observability dashboard with dark/light themes |
| Visualization | React Flow (`reactflow`), Recharts | Interactive planned-vs-actual DAG viewer and latency/token comparison charts |
| Testing | `pytest`, `vitest`, React Testing Library | Backend API/unit test suite (`10` tests) and frontend component suite (`4` tests) |

## 5. Key Implemented Features

- **Explainable Adaptive Routing:** Logs evaluated rules, selected model, and why alternatives were rejected for every request.
- **Dynamic Planned vs. Actual DAG:** Displays which nodes were planned, excluded, completed, skipped due to budget, failed, or added dynamically during escalation.
- **Hybrid Lexical RAG:** Extracts text from PDF, DOCX, TXT, MD, CSV, and JSON uploads, indexes overlapping 400-word chunks, ranks passages via BM25 + TF-IDF Cosine RRF, and evaluates retrieval using Recall@K and MRR.
- **Safe Deterministic Tooling:** Executes AST-sandboxed arithmetic (including parentheses and functions like `sqrt`, `pow`, `log`), percentages, unit conversions, and CAGR calculations before LLM synthesis.
- **Confidence & Hybrid Verification:** Combines heuristic confidence signals with deterministic checks and a live JSON-mode verifier model call.
- **Automatic Escalation & Recovery:** Escalates low-confidence fast-model responses when budget allows, backed by exponential-backoff retries and per-service circuit breakers.
- **Full Observability & History:** Tracks live token usage, measured latency, estimated API cost, SSE service traces, and persistent execution replay/comparison.

## 6. Benchmarking

`BenchmarkRunner` compares a fixed `ADVANCED_MODEL` baseline (`openai/gpt-oss-120b`) against NeuroRoute's adaptive pipeline on identical prompts. Latency, tokens, model calls, and success rate are measured directly; cost uses configured pricing (`$0.00005` fast, `$0.00059` advanced per 1K tokens), and quality uses the heuristic `ConfidenceEvaluator`.

Actual recorded live Groq run (`bench_5b6286f663`, `policy=balanced`, `limit=2`, prompts: `"What is object-oriented programming?"` and `"What does DNS stand for?"`):

| Metric | Fixed Baseline (`gpt-oss-120b`) | NeuroRoute Adaptive (`gpt-oss-20b`) | Difference |
|---|---|---|---|
| Average Latency | `995.10 ms` | `536.96 ms` | **46.04% faster** |
| Total Tokens (In / Out) | `672` (`184` / `488`) | `467` (`184` / `283`) | **30.51% fewer tokens** |
| Estimated Cost | `$0.000397` | `$0.000023` | **~94.2% lower cost** |
| Model Calls | `2` (`0` retries) | `2` (`0` retries) | `0.0%` |
| Heuristic Quality Score | `82.55` | `79.75` | `-2.80` |

*(Note: Automated runs recorded so far tested `limit=2` simple prompts; broader multi-category sweeps and human evaluation remain future evaluation work.)*

## 7. Limitations and Future Improvements

- **Heuristic Complexity & Confidence Scoring:** Complexity classification relies on keywords and a small 21-example Logistic Regression model, and confidence scores are uncalibrated heuristics rather than true probabilities. Future work would calibrate confidence using log-probabilities or historical benchmark feedback.
- **Lexical-Only Retrieval:** RAG currently fuses BM25 and TF-IDF cosine similarity without dense semantic embeddings, meaning pure synonym queries without overlapping terms can miss passages. Adding `sentence-transformers` embeddings and FAISS indexing is a natural next step.
- **Experimental Multimodal Support:** Image processing currently runs as a clearly labeled simulation (`is_live=False`), and while the backend supports Groq Whisper audio transcription, the frontend Live Execution UI does not yet include file-upload controls for image or audio attachments.
- **External API & Deployment Scope:** Inference relies on Groq API availability, and destructive management endpoints currently assume a trusted demo environment without user authentication.

## 8. Conclusion

NeuroRoute demonstrates a practical alternative to static single-model LLM pipelines by treating inference as dynamic computational orchestration. By analyzing query requirements upfront, assembling a tailored execution DAG, offloading deterministic math and document retrieval to specialized components, enforcing strict budgets, and verifying or escalating weak answers, it reduces unnecessary latency and token spend on simple requests while preserving reasoning depth where needed.
