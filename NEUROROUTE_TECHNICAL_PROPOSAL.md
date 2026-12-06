# NeuroRoute: Adaptive AI Computational Orchestration

**Technical Proposal, Architecture Specification, and Engineering Evaluation**  
**Track / Identifier:** `SNH-AI-02`  
**Repository Root:** `neuro-route`  
**Target Stack:** FastAPI, Groq Inference API, MongoDB, React 19, Vite, Tailwind CSS v4, React Flow, Recharts  

---

## 1. Executive Summary

Conventional LLM applications operate on a static execution model:

$$\text{Input} \rightarrow \text{Fixed Model} \rightarrow \text{Output}$$

Every request—whether a simple factual lookup, an arithmetic problem, or a multi-document architectural analysis—pays the latency, token cost, and failure characteristics of a single pre-configured language model. In practice, workloads vary sharply in reasoning depth, grounding requirements, deterministic precision needs, and cost sensitivity.

**NeuroRoute** (`SNH-AI-02`) is a budget-aware, confidence-gated AI inference orchestration system that replaces static pipelines with dynamically generated computational pathways. For every incoming request, NeuroRoute:

1. Normalizes and sanitizes the input (redacting sensitive credential patterns and screening for prompt-injection markers).
2. Estimates task complexity and structural requirements using a hybrid rule-heuristic and TF-IDF + Logistic Regression classifier (`HybridComplexityEstimator`).
3. Evaluates candidate model roles (`FAST_MODEL`, `ADVANCED_MODEL`, `VERIFICATION_MODEL`), execution policies (`speed_priority`, `balanced`, `quality_priority`, `token_economy`), and computational budget limits (`ComputationalBudgetManager`) to generate an auditable routing plan with explicit reasons for both the selected model and rejected alternatives.
4. Constructs a per-request **Directed Acyclic Graph (DAG)** (`ExecutionDAG`) that includes only the computational nodes required for that input (for example, skipping retrieval and tools on simple factual queries, or executing retrieval and tools in parallel before synthesis).
5. Executes the DAG with real-time Server-Sent Events (SSE) telemetry, bounded exponential-backoff retries, and per-service circuit breakers (`CircuitBreaker`).
6. Evaluates post-generation confidence via weighted heuristic signals (`ConfidenceEvaluator`), optionally verifies outputs using deterministic checks paired with a live JSON-mode LLM judge (`VerificationEngine`), and dynamically extends the DAG with an escalated advanced-model inference node (`EscalationController`) when confidence falls below threshold and budget remains.
7. Persists full execution records, planned-versus-actual graphs, routing decision trees, confidence evaluations, budgets, and benchmarks in MongoDB (with an automatic local disk fallback if MongoDB is unreachable).

Instead of claiming black-box intelligence, NeuroRoute records every model consideration, budget guardrail, node inclusion/exclusion decision, measured token count, and benchmark comparison so that experienced engineers can inspect and independently validate its behavior.

---

## 2. Problem Statement and Motivation

Fixed-model AI architectures suffer from seven structural inefficiencies in real-world engineering workloads:

1. **Over-provisioning on trivial queries:** Sending basic factual questions (e.g., `"What does DNS stand for?"`) to large reasoning models inflates tail latency and token spend without improving answer quality.
2. **Probabilistic computation on deterministic tasks:** Relying purely on autoregressive token prediction for arithmetic, financial formulas (such as CAGR), or unit conversions introduces calculation drift instead of invoking deterministic tools.
3. **Missing external grounding:** Static prompts fail when answers depend on private or recently uploaded documents (`.pdf`, `.docx`, `.txt`, `.md`, `.csv`, `.json`) unless retrieval is conditionally triggered.
4. **Absence of confidence-aware escalation:** Single-pass pipelines return low-confidence or uncertain outputs directly to callers instead of detecting weak responses and escalating selectively to stronger models.
5. **No independent verification step:** Complex synthesis or RAG-backed answers are rarely checked against retrieved evidence or tool outputs before reaching the user.
6. **Unbounded resource consumption:** Without explicit token, cost, latency, and call budgets enforced mid-execution, multi-step agents can overshoot cost caps or stall under retry storms.
7. **Opaque routing decisions:** Even systems with simple routers rarely log *why* one model was chosen, *why* alternatives were rejected, and *which* graph nodes were omitted or skipped.

### Challenge-to-Implementation Mapping

| Orchestration Challenge Requirement | NeuroRoute Architectural Solution | Primary Implementation Location |
|---|---|---|
| Dynamic model selection | Policy- and complexity-driven role routing (`FAST_MODEL` vs `ADVANCED_MODEL`) with rejected-alternative logging | `backend/app/services/routing/policy_engine.py` |
| Conditional retrieval decision | Query/document-triggered hybrid lexical retrieval (`BM25Okapi` + TF-IDF Cosine with RRF) | `backend/app/services/retrieval/rag_engine.py` |
| Modality routing (text, image, audio) | Modality detection with live text normalization, live Groq Whisper audio path, and experimental simulated vision/fallback | `backend/app/services/multimodal/router.py` |
| Deterministic external tool invocation | AST-validated calculator, CAGR, percentage, and unit-conversion engine | `backend/app/services/tools/executor.py` |
| Independent result verification | Deterministic consistency/grounding checks paired with live JSON-mode LLM verifier judgment | `backend/app/services/verification/verifier.py` |
| Computational budget allocation | Real-time tracking and enforcement of time, model calls, tokens, cost, and escalations | `backend/app/services/budget/manager.py` |
| Automatic escalation and termination | Confidence-threshold controller escalating to `ADVANCED_MODEL` or terminating cleanly on acceptance/exhaustion | `backend/app/services/escalation/controller.py` |
| Dynamic computational pathway | Separate planned vs actual runtime `ExecutionDAG` with node-level inclusion, skip, and failure state | `backend/app/services/graph_engine/dag.py` |
| Baseline comparison and validation | Side-by-side identical-prompt benchmark runner comparing fixed `ADVANCED_MODEL` against adaptive routing | `backend/app/services/benchmarking/runner.py` |

---

## 3. Proposed Solution

NeuroRoute implements a 10-stage orchestration lifecycle executed by `NeuroRouteOrchestrator.execute_query` in `backend/app/services/orchestrator.py`:

```
Input -> Input Understanding -> Complexity Estimation -> Candidate Evaluation
-> Adaptive Routing -> Dynamic Execution DAG -> Confidence Evaluation
-> Verification -> Escalation or Termination -> Final Response
```

### Architecture Diagram

```mermaid
flowchart TD
    IN["User Query and Optional Files / Modality"] --> SEC["Input Understanding: Redact Secrets and Injection Check"]
    SEC -->|"Blocked if strict policy active"| TERM_BLK["Terminate: blocked_prompt_injection"]
    SEC --> MOD["Modality Detection: text / image / audio"]
    MOD --> COMP["Hybrid Complexity Estimator: Rule Heuristics + TF-IDF LogReg"]
    COMP --> ROUTE["Adaptive Routing Policy Engine: Policies, Budgets, Capabilities"]
    ROUTE --> PLAN["ExecutionDAG Snapshot: Planned Graph and Node Decisions"]
    PLAN -->|"If modality != text"| MM["Multimodal Adapter: Whisper Live or Simulated"]
    PLAN -->|"If retrieval_required"| RAG["Hybrid RAG Engine: BM25 + TF-IDF Cosine RRF"]
    PLAN -->|"If tool_required"| TOOL["Safe Tool Executor: AST Math, CAGR, Units"]
    PLAN --> GEN["Primary Inference: Selected Groq Model"]
    MM --> GEN
    RAG --> GEN
    TOOL --> GEN
    GEN --> CONF["Confidence Evaluator: Weighted Heuristic Signals"]
    CONF -->|"If verification_required and budget allows"| VER["Verification Engine: Deterministic Checks + LLM Judge"]
    CONF -->|"No verification required"| ESC_CHK{"Confidence >= Accept Threshold?"}
    VER --> ESC_CHK
    ESC_CHK -->|"Yes"| OUT["Persist Bundle to MongoDB / Local Fallback and Return"]
    ESC_CHK -->|"No and Budget Allows and Not Advanced Model"| ESC["Dynamic Node: Escalation to ADVANCED_MODEL"]
    ESC --> RECONF["Re-evaluate Confidence and Record Delta"]
    RECONF --> OUT
    ESC_CHK -->|"No and Budget Exhausted or Max Capability"| OUT
```

### Stage-by-Stage Responsibilities and Failure Modes

| Stage | Responsibility | Inputs / Outputs | Decision Criteria | Failure Handling |
|---|---|---|---|---|
| **1. Input Understanding & Guard** | Redacts secret patterns (`gsk_*`, `sk-*`, MongoDB passwords, Bearer tokens), screens for prompt injection, initializes MongoDB record (`status="running"`). | Raw `QueryRequest` $\rightarrow$ `sanitized_query`, security flags. | Regex matches in `core/security.py`; optional blocking if `block_prompt_injection` is enabled. | If blocked, terminates immediately with `status="failed"` and saves audit event; otherwise logs redaction/injection to `recovery_events`. |
| **2. Modality Detection** | Classifies request as `text`, `image`, or `audio`. | `req.modality`, `image_base64`, `audio_base64` $\rightarrow$ canonical modality string. | Explicit valid modality takes precedence over payload presence. | Defaults safely to `"text"`. |
| **3. Complexity Estimation** | Produces numerical complexity score ($0\text{--}100$), discrete tier (`EASY`, `MEDIUM`, `COMPLEX`), and capability flags. | `sanitized_query`, `modality`, `has_documents` $\rightarrow$ `ComplexityResult`. | Blended rule heuristic (70%) + TF-IDF/LogisticRegression probability boost (30%). | Deterministic classifier requires no external network call and always returns valid bounds. |
| **4. Candidate Evaluation & Routing** | Selects `FAST_MODEL` vs `ADVANCED_MODEL`, determines optional branches, builds `decision_tree` and `rejected_alternatives`. | `ComplexityResult`, `BudgetConfig`, `policy_preset`, `allowed_models` $\rightarrow$ `RoutingPlan`. | Policy rules, cost floor (`max_cost_usd >= 0.002` for `ADVANCED_MODEL`), and allowed-model filter. | Falls back to first allowed/registry model if configured list excludes the initial choice. |
| **5. Dynamic DAG Generation** | Materializes minimal initial DAG and records `planned_graph` + per-node `INCLUDED`/`EXCLUDED` reasons. | `RoutingPlan` $\rightarrow$ `ExecutionDAG`. | Node added only if its corresponding plan flag (`multimodal_required`, `retrieval_required`, `tool_required`, `verification_required`) is true. | Pure in-memory construction; cannot fail on external I/O. |
| **6. Parallel DAG Execution** | Executes ready DAG nodes in topological batches (`max_parallel`, default 3) via `asyncio.gather`. | Node dependency graph $\rightarrow$ node latencies, tokens, outputs. | Dependency status in `("completed", "skipped")` and `budget.can_afford(...)`. | Budget exhaustion marks remaining inference/verifier nodes `skipped`. Node exceptions mark node `failed`, emit `node_failed`, and save `recovery_events`. |
| **7. Confidence Evaluation** | Scores generated response across relevance, completeness, evidence, and consistency. | Query, answer, chunks, tool outputs, verification status $\rightarrow$ `ConfidenceResult`. | Threshold comparison (`accept_threshold`, default `75.0`). | `force_low_confidence_demo=True` yields deterministic low score (`42.0`) to exercise escalation cleanly. |
| **8. Verification** | Checks tool incorporation, response substance, and optional live JSON-mode LLM grounding/consistency. | Query, answer, chunks, tools $\rightarrow$ pass/fail verdict and `issues[]`. | Invokes `groq_verification_model` if deterministic checks pass, live client exists, and budget affords `est_tokens=200`. | LLM/JSON errors fall back cleanly to deterministic verdict without crashing the execution. |
| **9. Escalation or Termination** | Decides `accept`, `escalate_to_advanced_model`, or `terminate`. | `ConfidenceResult`, `ComputationalBudgetManager`, `current_model`. | Escalates once if confidence < threshold, `can_escalate()` is true, and `current_model != ADVANCED_MODEL`. | Escalation API errors mark `escalation_advanced` node `failed`, log `groq_api_failure`, and return cleanly. |
| **10. Persistence & Response** | Upserts execution bundle across MongoDB collections (or atomic local JSON fallback) and emits `execution_completed`. | Complete telemetry + answer $\rightarrow$ `QueryResponse`. | `mongo_manager.connected` selects MongoDB vs `local_fallback_store.json`. | Request-level timeout enforced via `asyncio.wait_for(..., timeout=settings.request_timeout_seconds)`. |

---

## 4. Explainable Adaptive Model Selection

### Model Registry and Configured Active Models

The routing registry in `backend/app/services/routing/policy_engine.py` reads model IDs dynamically from `Settings` (`backend/app/core/config.py`, resolved via absolute path to `backend/.env`):

| Logical Role | Active Environment Model (`backend/.env`) | Code Default Fallback | Tier | Configured Pricing / 1K Tokens | Reference Avg Latency | Minimum Target Complexity |
|---|---|---|---|---|---|---|
| `FAST_MODEL` | `openai/gpt-oss-20b` | `llama-3.1-8b-instant` | `lightweight` | \$0.00005 | 220.0 ms | `EASY` |
| `ADVANCED_MODEL` | `openai/gpt-oss-120b` | `llama-3.3-70b-versatile` | `advanced` | \$0.00059 | 620.0 ms | `MEDIUM` |
| `VERIFICATION_MODEL` | `openai/gpt-oss-120b` | `llama-3.3-70b-versatile` | `verifier` | \$0.00059 | 580.0 ms | `COMPLEX` |

> **Transparency Note:** Token cost estimates in `GroqProviderService` use the configured per-1K-token rates above (`$0.00005` for `FAST_MODEL`, `$0.00059` for `ADVANCED_MODEL` / `VERIFICATION_MODEL`), while token counts and end-to-end latencies are measured directly from live Groq API responses and `time.perf_counter()`.

### Hybrid Complexity Estimation

Before any model is invoked, `HybridComplexityEstimator.estimate` computes a 0–100 complexity score combining deterministic linguistic heuristics with a scikit-learn `TfidfVectorizer` (1–2 n-grams, max 500 features) + `LogisticRegression` classifier trained on 21 labeled examples (`EASY`, `MEDIUM`, `COMPLEX`):

1. **Rule score ($S_{\text{rule}}$):** Starts at `15.0` and adds:
   - Word count factor: $\min(25.0,\; 0.8 \times \text{words})$
   - Multi-step reasoning keyword matches (`design`, `architect`, `scalable`, `distributed`, `trade-off`, `compare`, `analyze`, `consensus`, `fault tolerance`, etc.): $\min(30.0,\; 12.0 \times |\text{reasoning\_hits}|)$
   - Subproblem separators (`" and "` and `","`): $\min(15.0,\; 6.0 \times (\text{subproblems} - 1))$
   - Retrieval or uploaded document trigger: `+12.0`
   - Non-text modality (`image` or `audio`): `+15.0`
2. **ML boost ($S_{\text{ml}}$):** Let $p_{\text{COMPLEX}}, p_{\text{MEDIUM}}$ be the Logistic Regression class probabilities:
   $$\text{ml\_boost} = 25.0 \cdot p_{\text{COMPLEX}} + 10.0 \cdot p_{\text{MEDIUM}}$$
3. **Blended score:**
   $$\text{score} = \min\left(100.0,\; \text{round}\big(0.7 \cdot S_{\text{rule}} + 0.3 \cdot (20.0 + 2.5 \cdot \text{ml\_boost}),\; 1\big)\right)$$
4. **Tier assignment:** `COMPLEX` if $\text{score} \ge 65.0$, `MEDIUM` if $\text{score} \ge 35.0$, else `EASY`.

Capability flags are derived transparently:
- `retrieval_required`: explicit `document_ids` provided or query contains retrieval terms (`document`, `uploaded`, `pdf`, `docx`, `according to`, `summarize`, `compare the`, etc.).
- `tool_required`: query matches arithmetic patterns (`\d+ [+-*/^] \d+`) or math keywords (`calculate`, `compute`, `cagr`, `percentage`, `convert`, `sqrt`, `formula`, etc.).
- `verification_required`: `True` when `COMPLEX`, or `MEDIUM` with retrieval, or when `quality_priority` policy forces verification.

### Execution Policies

| Policy Preset | Fast Model Preference | Force Verification | Default Cost Cap | Default Time Cap | Default Token Cap | Max Calls | Max Retries | Accept Threshold |
|---|---|---|---|---|---|---|---|---|
| `speed_priority` | Yes (for non-`COMPLEX`) | No | \$0.020 | 8,000 ms | 2,500 | 2 | 1 | 65.0 |
| `balanced` | Complexity-driven | No | \$0.100 | 15,000 ms | 6,000 | 4 | 2 | 75.0 |
| `quality_priority` | Always `ADVANCED_MODEL` | Yes | \$0.250 | 30,000 ms | 10,000 | 6 | 3 | 82.0 |
| `token_economy` | Yes (for non-`COMPLEX`) | No | \$0.005 | 10,000 ms | 1,500 | 2 | 1 | 70.0 |

### Candidate Ranking, Rejection, and Decision Auditability

`AdaptiveRoutingPolicyEngine.plan` evaluates four explicit rules sequentially and persists both `decision_tree` and `models_considered` to MongoDB's `routing_decisions` collection:

1. **Step 1 (`complexity_and_policy_check`):** Maps `EASY` queries (or non-`COMPLEX` queries under `speed_priority` / `token_economy`) to `FAST_MODEL`, and `MEDIUM`/`COMPLEX` (or `quality_priority`) to `ADVANCED_MODEL`.
2. **Step 2 (`budget_sufficiency_check`):** If `target_role == "ADVANCED_MODEL"` and `budget.max_cost_usd < 0.002`, downgrades `target_role` to `FAST_MODEL` and records a `RejectedAlternative` citing the exact threshold violation.
3. **Step 3 (`rag_and_tool_activation`):** Records whether `rag` and `tool` nodes are activated.
4. **Step 4 (`verification_policy_check`):** Sets `verification_required` if complexity/RAG requires it or `preset["force_verification"]` is enabled.

Any model in `get_model_registry()` can also be filtered by persisted `allowed_models` configuration; if excluded, the engine rejects it explicitly and selects the next permitted candidate.

#### Real Recorded Example: Candidate Evaluation (`exec_6271e9d5a1ad`)

For the recorded query `"What is object-oriented programming?"` under `balanced` policy (`complexity_score = 24.1`, `EASY`, `budget.max_cost_usd = 0.10`):

| Candidate Model | Role | Outcome | Recorded Decision Reason |
|---|---|---|---|
| `openai/gpt-oss-20b` | `FAST_MODEL` | **SELECTED** | `"Low task complexity (24.1/100, EASY) fits FAST_MODEL.; Available budget ($0.1000, 6000 tokens) is sufficient."` |
| `openai/gpt-oss-120b` | `ADVANCED_MODEL` | **REJECTED** | `"Not selected; FAST_MODEL matched EASY complexity & 'balanced' policy."` |
| `openai/gpt-oss-120b` | `VERIFICATION_MODEL` | **DEFERRED** | `"Not selected; FAST_MODEL matched EASY complexity & 'balanced' policy."` (Deferred until post-generation if verification is scheduled.) |

> **Important Epistemic Distinction:** Complexity scores ($0\text{--}100$) and confidence scores ($0\text{--}100$) are **deterministic routing and quality heuristics**, not calibrated probabilities of factual correctness.

---

## 5. Dynamic Execution Graph

Unlike fixed frameworks that maintain one static pipeline and merely toggle display flags, `ExecutionDAG.build_initial_plan` constructs a tailored graph per request and stores two distinct snapshots in MongoDB (`execution_graphs`):

1. **Planned Execution Graph (`planned_graph`):** The initial computational topology generated after routing, accompanied by `node_decisions` recording why optional nodes (`multimodal`, `rag`, `tool`, `verifier`) were `INCLUDED` or `EXCLUDED`.
2. **Actual Executed Graph (`nodes`, `edges`):** Updated at runtime as nodes execute in topological batches (`run_ready_nodes`), capturing node status (`pending`, `running`, `completed`, `skipped`, `failed`, `escalated`), actual `latency_ms`, `tokens`, `estimated_cost_usd`, `output_ref`, and `error_details`.

### Divergent Pathways Across Inputs

```mermaid
flowchart LR
    subgraph Simple["Path A: Simple Factual Query"]
        A1["input_norm (completed)"] --> A2["complexity (completed)"]
        A2 --> A3["router (completed)"]
        A3 --> A4["generator: gpt-oss-20b (completed)"]
        A4 --> A5["confidence (completed)"]
    end

    subgraph ComplexRAG["Path B: RAG + Tool + Verification + Escalation"]
        B1["input_norm (completed)"] --> B2["complexity (completed)"]
        B2 --> B3["router (completed)"]
        B3 -->|"parallel"| B4["rag (completed)"]
        B3 -->|"parallel"| B5["tool (completed)"]
        B4 --> B6["generator (completed)"]
        B5 --> B6
        B6 --> B7["confidence (completed)"]
        B7 --> B8["verifier (completed)"]
        B7 -->|"if confidence < threshold"| B9["escalation_advanced: gpt-oss-120b (escalated)"]
    end
```

### Runtime Graph State Transitions & SSE Streaming

- **Skipped nodes:** Before running `generator` or `verifier`, the DAG handler checks `budget.can_afford(...)`. If time, model calls, token budget, or cost budget would be exceeded, `dag.mark_skipped(node_id, reason)` sets `status = "skipped"` and appends a `SKIPPED` entry to `node_decisions`.
- **Failed nodes:** If a handler raises an exception (e.g., exhausted Groq API retries or AST tool failure), `ExecutionDAG.execute_node` sets `status = "failed"`, populates `error_details`, and records a `node_failed` event. Downstream dependent nodes remain unexecuted unless dependencies are satisfied (`status in ("completed", "skipped")`).
- **Dynamic escalation expansion:** If `EscalationController.should_escalate(...)` triggers after initial execution, `orchestrator.py` dynamically calls `dag.add_node("escalation_advanced", ...)` connected from `"confidence"`, executes the stronger model, and sets its status to `"escalated"` (or `"failed"` on exception).
- **Live SSE Streaming:** Every stage emits structured events to `ExecutionEventBus` (`event_bus.emit`), streamed in real time via `GET /api/v1/executions/{execution_id}/events/stream` (`text/event-stream`). Late subscribers receive all prior persisted events before subscribing to live `asyncio.Queue` updates until `execution_completed` or `execution_terminated`.

---

## 6. Confidence, Verification, and Recovery

### Multi-Signal Confidence Evaluation

`ConfidenceEvaluator.evaluate` computes four normalized signals ($0\text{--}100$) and combines them into an overall heuristic score:

$$\text{Confidence} = 0.30 R + 0.25 C + 0.25 E + 0.20 S$$

where:
- **Relevance ($R$):** Lexical query-term overlap against the candidate answer: $\min(100,\; 60 + 40 \cdot \frac{|Q \cap A|}{\max(1, |Q|)})$.
- **Completeness ($C$):** Word-count adequacy signal: $\min(100,\; 55 + \min(45,\; 0.9 \cdot \text{words}(A)))$.
- **Evidence ($E$):** Derived from average RRF hybrid score of `retrieved_chunks` when RAG ran ($\min(100,\; 70 + 800 \cdot \bar{h})$), `95.0` when all invoked tools succeeded, or `78.0` for ungrounded recall.
- **Consistency ($S$):** `90.0` if `verification_passed` is `True`, otherwise `45.0`.

If `force_low_confidence_demo=True`, the evaluator returns `42.0` (`verification_status="FAILED"`) so reviewers can deterministically inspect the escalation loop on demand.

### Hybrid Verification (Deterministic + Live LLM Judge)

`VerificationEngine.verify` executes a two-tier pipeline:

1. **Tier 1 — Deterministic Checks (Zero LLM Cost):**
   - Rejects excessively short answers (`len(answer.strip()) < 15` or `< 30` when RAG chunks exist).
   - Flags explicit uncertainty phrasing (`"not completely sure"`).
   - Verifies that every successful deterministic tool result (`tool_outputs[i]["result"]`) is actually incorporated into the generated answer.
2. **Tier 2 — Live LLM Judge (`groq_verification_model`):**
   - When Tier 1 passes, `use_llm_verifier=True`, and a live `AsyncGroq` client is present (and DAG budget affords `est_tokens=200`), the engine prompts `openai/gpt-oss-120b` in strict JSON mode (`response_format={"type": "json_object"}`) with the question, candidate answer, top retrieved passages, and tool outputs to flag factual inconsistencies or hallucinations.
   - If the LLM judge call or JSON parsing fails, the engine degrades cleanly (`method="deterministic_fallback (...)"`) instead of aborting the user's execution.

### Escalation, Budget Termination, Retries, and Circuit Breakers

- **Escalation & Termination (`EscalationController`):**
  - Accepts immediately if `confidence_score >= accept_threshold` (`termination_reason="confidence_accepted"`).
  - Terminates if `budget.can_escalate()` is `False` (checks `consumed_escalations < max_escalations` and reserves `est_tokens=400`, `est_cost_usd=0.003`, `is_model_call=True`).
  - Escalates to `ADVANCED_MODEL` if `current_model != groq_advanced_model`, recording previous vs updated confidence and `improved = updated > prev` (`termination_reason="escalated_and_accepted"`).
  - Otherwise terminates with `"max_capability_reached"`.
- **Retries & Circuit Breaker (`recovery/handler.py`):**
  - `GroqProviderService.generate` wraps SDK calls in `execute_with_recovery` with bounded retries (`max_retries`, default `2`, configurable `0--5`), exponential backoff ($0.25 \cdot 2^{\text{attempt}} + \text{Uniform}(0, 0.05)$ seconds), retryability filtering (`RateLimitError`, `APITimeoutError`, `APIConnectionError`, HTTP `>= 500`), and per-service `CircuitBreaker(failure_threshold=3, reset_timeout_s=30.0)` with automatic half-open probing.
  - All retry recoveries and exhausted failures are persisted in `recovery_events` and surfaced on the **Reliability & Security** dashboard view.

---

## 7. Retrieval and Tool Intelligence

### Hybrid Lexical RAG Pipeline (`HybridRAGEngine`)

1. **Document Ingestion & Validation:** `POST /api/v1/documents/upload` validates file extensions (`.txt`, `.md`, `.csv`, `.json`, `.pdf`, `.docx`), enforces `max_upload_size_mb` (default `10 MB`), extracts text via `pypdf` (`PdfReader`) or `python-docx` (`DocxDocument`), and rejects empty/unextractable files with HTTP `400`.
2. **Chunking & Persistence:** Splits text into overlapping word windows (`chunk_size=400` words, `overlap=60` words) and persists metadata in MongoDB `documents` and passages in `document_chunks`. At backend startup (`main.py` `lifespan`), persisted chunks are reloaded into memory and indices are rebuilt (`load_chunks`).
3. **Dual Lexical Scoring + Reciprocal Rank Fusion (RRF):**
   - **BM25 (`BM25Okapi`):** Scores whitespace-lowercased query tokens against tokenized chunks.
   - **TF-IDF Cosine Similarity (`TfidfVectorizer(stop_words="english")`):** Computes cosine similarity between the query TF-IDF vector and chunk matrix.
   - **RRF Fusion:** With smoothing constant $k = 60.0$, ranks $r_{\text{bm25}}(d)$ and $r_{\text{tfidf}}(d)$ are fused as:
     $$\text{RRF}(d) = \frac{1.0}{60.0 + r_{\text{bm25}}(d) + 1} + \frac{2.0}{60.0 + r_{\text{tfidf}}(d) + 1}$$
   - Top-$K$ passages (default $K=4$, optionally scoped to `document_ids`) are returned with individual `bm25_score`, `dense_score` (TF-IDF cosine), `hybrid_score`, and rank explanations.
4. **Retrieval Evaluation:** `evaluate_retrieval` computes **Recall@K** and **Mean Reciprocal Rank (MRR)** via `POST /api/v1/rag/evaluate` and stores evaluation summaries in `rag_evaluations`.

> **Explicit Retrieval Limitation:** Although `requirements.txt` includes `faiss-cpu` and `sentence-transformers` and field names reference `dense_score`, the active retrieval implementation uses **TF-IDF cosine similarity + BM25 RRF** (`semantic_embeddings_available: False`). It does not yet compute neural dense embeddings, so queries relying purely on synonyms without lexical overlap may have lower recall.

### Deterministic Tool Execution (`SafeToolExecutor`)

When `tool_required=True`, `SafeToolExecutor` runs deterministically prior to generation (and feeds verified tool outputs into the generator prompt and verifier):

- **Financial CAGR:** Parses starting value, ending value, and duration in years to compute $\left(\left(\frac{V_{\text{end}}}{V_{\text{start}}}\right)^{1/n} - 1\right) \times 100$.
- **Percentages:** Computes `X% of Y` accurately (e.g., `"What is 15% of 2000?"` $\rightarrow$ `300.0`).
- **Unit Conversions:** Deterministic conversion across `km`/`m`, `kg`/`g`, `GB`/`MB`, and Celsius/Fahrenheit (`C`/`F`).
- **AST-Validated Arithmetic:** Parses mathematical expressions (including parentheses) via Python `ast.parse(..., mode="eval")` and recursively evaluates only allowlisted binary/unary operators (`+`, `-`, `*`, `/`, `//`, `%`, `**` with exponent bound $|\text{exp}| \le 1000$), constants (`pi`, `e`), and math functions (`sqrt`, `abs`, `round`, `pow`, `min`, `max`, `log`, `log10`). Code execution (`exec`/`eval`/attribute access/imports) is structurally impossible.

---

## 8. Technology Architecture

| Layer | Technology | Repository Verification | Role and Architectural Rationale |
|---|---|---|---|
| **Backend Runtime** | Python 3.13 + FastAPI + Uvicorn | `backend/.venv`, `app/main.py` | Async request handling, Pydantic schema validation, native SSE streaming (`StreamingResponse`). |
| **Inference Provider** | Groq SDK (`AsyncGroq`) | `app/services/inference/provider.py` | Low-latency hosted inference on `openai/gpt-oss-20b`, `openai/gpt-oss-120b`, and `whisper-large-v3-turbo` with `stream=True` and JSON mode support. |
| **Persistence** | MongoDB Atlas + PyMongo `AsyncMongoClient` + Atomic JSON Fallback | `app/database/mongodb.py`, `app/database/repository.py` | Document model maps naturally to nested DAG nodes, routing trees, and benchmarks; atomic `local_fallback_store.json` prevents data loss when Atlas is unreachable. |
| **ML & Lexical IR** | `scikit-learn`, `rank-bm25`, `numpy` | `estimator.py`, `rag_engine.py` | Zero-external-call complexity classification (`TfidfVectorizer` + `LogisticRegression`) and hybrid BM25 + TF-IDF cosine retrieval. |
| **Document Parsers** | `pypdf`, `python-docx`, `python-multipart` | `rag_engine.py`, `api/router.py` | Multi-format ingestion for `.pdf`, `.docx`, `.txt`, `.md`, `.csv`, `.json`. |
| **Frontend UI** | React 19, Vite 6, Tailwind CSS v4, Lucide React | `frontend/package.json` | Modular 9-page observability console with lazy route loading and minimal Midnight Intelligence dark/light themes. |
| **Graph & Telemetry Viz** | `reactflow` (v11), `recharts` (v2), `axios`, `EventSource` | `ExecutionGraphView.jsx`, `BenchmarkLabPage.jsx`, `App.jsx` | Interactive planned-vs-actual DAG inspection, latency/token charts, and real-time SSE trace streaming. |
| **Testing** | `pytest` / `pytest-asyncio` / `FastAPI TestClient`, `vitest` / `@testing-library/react` | `backend/tests/test_neuroroute.py`, `frontend/src/App.test.jsx` | End-to-end API, routing, persistence, tool, security, and UI component regression coverage. |

---

## 9. Benchmarking and Experimental Evaluation

### Experimental Methodology

`BenchmarkRunner` (`backend/app/services/benchmarking/runner.py`) evaluates NeuroRoute against a fixed advanced-model baseline under identical prompt inputs:

- **Baseline Mode:** Every query is routed directly to `GROQ_ADVANCED_MODEL` (`openai/gpt-oss-120b`) with no complexity routing or tool offloading.
- **NeuroRoute Adaptive Mode:** Identical prompts pass through `HybridComplexityEstimator`, `AdaptiveRoutingPolicyEngine` (with selectable `policy_preset`, defaulting to `balanced`), conditional `SafeToolExecutor`, and the selected Groq model (`openai/gpt-oss-20b` or `openai/gpt-oss-120b`).
- **Default 8-Prompt Suite Categories:** `simple_factual` (2), `math_tool` (2), `medium_reasoning` (1), `programming` (1), and `complex_design` (2), plus support for custom prompt lists and `repeats` (1–5).
- **Metric Classification:**
  - **Measured:** End-to-end latency (`ms`, `time.perf_counter()`), input/output/total tokens (`resp.usage`), model calls, retries, and task success rate (`%`).
  - **Estimated:** API cost (`USD`, derived from configured pricing rates) and quality score (`ConfidenceEvaluator` 0–100 heuristic).
  - **Unavailable:** Human-annotated ground-truth accuracy.

### Recorded Benchmark Results (Actual Live Groq Runs in MongoDB)

The table below presents **actual recorded benchmark runs** persisted in the repository's MongoDB `benchmarks` collection (no synthetic or interpolated values):

| Metric | Latest Live Run (`bench_5b6286f663`, 2026-12-06) | Prior Live Run (`bench_b6e156ed81`, 2026-12-05) |
|---|---|---|
| **Execution Mode** | `live_groq` (`balanced`, `repeats=1`, `limit=2`) | `live_groq` (`repeats=1`, `limit=2`) |
| **Baseline Model / Fast Model** | `openai/gpt-oss-120b` / `openai/gpt-oss-20b` | `openai/gpt-oss-120b` / `openai/gpt-oss-20b` |
| **Baseline Avg Latency (Std)** | 995.10 ms (`std = 793.66`) | 1012.40 ms (`std = 662.67`) |
| **Adaptive Avg Latency (Std)** | 536.96 ms (`std = 191.32`) | 483.96 ms (`std = 324.95`) |
| **Latency Reduction** | **46.04%** | **52.20%** |
| **Baseline Total Tokens (In / Out)** | 672 (184 / 488) | 758 (184 / 574) |
| **Adaptive Total Tokens (In / Out)** | 467 (184 / 283) | 593 (184 / 409) |
| **Token Reduction** | **30.51%** | **21.77%** |
| **Baseline vs Adaptive Model Calls** | 2 vs 2 (`0.0%` call reduction, 0 retries) | 2 vs 2 (`0.0%` call reduction, 0 retries) |
| **Estimated Cost (Baseline vs Adaptive)** | \$0.000397 vs \$0.000023 | \$0.000447 vs \$0.000030 |
| **Success Rate (Baseline vs Adaptive)** | 100.0% vs 100.0% | 100.0% vs 100.0% |
| **Avg Heuristic Quality (Delta)** | 82.55 vs 79.75 (`-2.80`, warning=`false`) | 82.00 vs 79.75 (`-2.25`, warning=`false`) |

#### Per-Prompt Breakdown (`bench_5b6286f663`)

| Query ID | Prompt | Adaptive Model | Baseline Latency / Tokens / Quality | Adaptive Latency / Tokens / Quality |
|---|---|---|---|---|
| `q_001` | `"What is object-oriented programming?"` | `openai/gpt-oss-20b` | 1556.30 ms / 474 tok / 86.5 | 672.24 ms / 328 tok / 86.5 |
| `q_002` | `"What does DNS stand for?"` | `openai/gpt-oss-20b` | 433.89 ms / 198 tok / 78.6 | 401.67 ms / 139 tok / 73.0 |

### Measurement Limitations and Potential Bias

1. **Sample size in CI/automated benchmark runs:** The recorded `limit=2` test runs evaluate only `simple_factual` prompts (`q_001`, `q_002`), which naturally showcase `FAST_MODEL` speed/cost savings and do not reflect full 8-prompt mixed-tier benchmarks where `COMPLEX` queries route to `ADVANCED_MODEL` or `VERIFICATION_MODEL`.
2. **Heuristic quality metric:** `BenchmarkRunner` evaluates quality using `ConfidenceEvaluator` (overlap, length, and evidence heuristics), not human preference ratings or exact-match benchmarks (such as MMLU or GSM8K). Notice in `q_002`, shorter fast-model answers scored slightly lower (`73.0` vs `78.6`) largely because the completeness heuristic rewards response word count.
3. **Verifier isolation in benchmark loop:** `BenchmarkRunner.run` benchmarks single-pass routing + tools (`estimator -> router -> tool -> provider`) and does not run the full multi-step escalation/LLM-verifier loop executed by `NeuroRouteOrchestrator.execute_query`.

---

## 10. Real-World Demonstration Scenarios

All six scenarios below map directly to **actual recorded executions** persisted in NeuroRoute's MongoDB `executions` collection (`is_live_inference=True` for live Groq scenarios):

### Scenario 1: Simple Factual Query (Minimal Fast-Path DAG)
- **Recorded Execution:** `exec_6271e9d5a1ad` (`"What is object-oriented programming?"`, policy: `balanced`)
- **Detected Requirements:** Complexity `24.1/100` (`EASY`), `direct_recall`, `retrieval=False`, `tool=False`, `verification=False`.
- **Selected Pathway & Rejected Alternatives:** Selected `FAST_MODEL` (`openai/gpt-oss-20b`); rejected `ADVANCED_MODEL` (`openai/gpt-oss-120b`) as unnecessary for `EASY` complexity; deferred `VERIFICATION_MODEL`.
- **Execution Sequence:** `input_norm -> complexity -> router -> generator (gpt-oss-20b) -> confidence`.
- **Actual Outcome:** Completed live in `1353.12 ms`, `311` total tokens, estimated cost `$0.000016`, confidence `83.5/100`, `termination_reason="confidence_accepted"`.

### Scenario 2: Complex Multi-Step Reasoning (Advanced Model + Verification)
- **Recorded Execution:** `exec_8766b223c2fb` (`"Design a scalable multi-tenant SaaS backend with authentication, caching, database isolation, and fault tolerance."`)
- **Detected Requirements:** Complexity `67.6/100` (`COMPLEX`), `multi_step_synthesis`, `verification_required=True`, `retrieval=False`, `tool=False`.
- **Selected Pathway & Rejected Alternatives:** Selected `ADVANCED_MODEL` (`openai/gpt-oss-120b`); `FAST_MODEL` bypassed because complexity exceeded the `35.0` threshold and required deep multi-tenant architecture reasoning.
- **Execution Sequence:** `input_norm -> complexity -> router -> generator (gpt-oss-120b) -> confidence -> verifier`.
- **Actual Outcome:** Completed live in `7563.88 ms`, `3179` total tokens, estimated cost `$0.001876`, confidence `89.1/100`, `termination_reason="confidence_accepted"`.

### Scenario 3: Mathematical Calculation Requiring Deterministic Tools
- **Recorded Execution:** `exec_0cc8a63c404e` (`"Calculate the compound annual growth rate from 10,000 to 16,000 over 4 years."`, policy: `balanced`)
- **Detected Requirements:** Complexity `41.0/100` (`MEDIUM`), `deterministic_computation`, `tool_required=True`.
- **Selected Pathway:** Selected `ADVANCED_MODEL` (`openai/gpt-oss-120b`) with `tool` node (`financial_calculator`) feeding verified CAGR (`12.47%`) into generation.
- **Execution Sequence:** `input_norm -> complexity -> router -> tool (financial_calculator) -> generator -> confidence`.
- **Actual Outcome:** Completed live in `1332.14 ms`, `382` total tokens, `components_used=["tool"]`, confidence `86.7/100` (boosted by deterministic tool evidence score `95.0`), `termination_reason="confidence_accepted"`.

### Scenario 4: Uploaded-Document Question Requiring RAG & Verification
- **Recorded Execution:** `exec_3e41eae52745` (`"Compare the authentication mechanisms described in these uploaded documents."`, policy: `balanced`)
- **Detected Requirements:** Complexity `46.3/100` (`MEDIUM`), `document_grounding`, `retrieval_required=True`, `verification_required=True` (automatically enabled for `MEDIUM` + RAG).
- **Selected Pathway:** `HybridRAGEngine` retrieves top-$K$ chunks from indexed documents (`oauth2_jwt_architecture.txt`, `mtls_service_mesh_security.txt`) via BM25 + TF-IDF cosine RRF, feeds them to `openai/gpt-oss-120b`, and runs `verifier`.
- **Execution Sequence:** `input_norm -> complexity -> router -> rag -> generator -> confidence -> verifier`.
- **Actual Outcome:** Completed live in `4972.08 ms`, `2865` total tokens, estimated cost `$0.001690`, `components_used=["rag", "verifier"]`, confidence `82.3/100`, `termination_reason="confidence_accepted"`.

### Scenario 5: Strict Token / Cost Budget Enforcement (Graceful Skip & Termination)
- **Recorded Execution:** `exec_5b5398a60e4c` (`"Design a distributed consensus engine using Raft and Paxos with multi-region replication."`, policy: `token_economy`, tight budget cap)
- **Detected Requirements:** Complexity `59.2/100` (`MEDIUM`); `token_economy` + tight `max_cost_usd`/`max_tokens` downgraded model selection to `openai/gpt-oss-20b`.
- **Execution Sequence:** `input_norm -> complexity -> router`; before invoking `generator`, `budget.can_afford(est_tokens=300)` failed against the remaining token cap, calling `dag.mark_skipped("generator", ...)`.
- **Actual Outcome:** Completed in `245.31 ms`, `0` model tokens, `$0.0` cost, `termination_reason="budget_exhausted"`.

### Scenario 6: Low-Confidence Answer Triggering Advanced-Model Escalation
- **Recorded Execution:** `exec_bf561826f4db` (`"What is Python?"`, policy: `balanced`, `force_low_confidence_demo=True`)
- **Detected Requirements:** Complexity `22.9/100` (`EASY`); initially routed to `FAST_MODEL` (`openai/gpt-oss-20b`).
- **Execution Sequence:** Initial generation triggered controlled low confidence (`42.0 < 75.0`). `EscalationController` verified `budget.can_escalate()`, dynamically appended node `escalation_advanced` (`openai/gpt-oss-120b`), regenerated a live answer, and re-evaluated confidence.
- **Actual Outcome:** Completed live in `859.45 ms`, `287` total tokens, `escalation_count=1`, `components_used=["escalation_advanced"]`, updated confidence `84.5/100`, `termination_reason="escalated_and_accepted"`.

---

## 11. Security, Reliability, and Resource Management

| Protection / Reliability Control | Implementation Details | Status & Honest Scope |
|---|---|---|
| **Input Schema Validation** | Pydantic `QueryRequest`, `BudgetConfig`, and `ConfidenceThresholds` enforce query length (`1--20,000` chars) and numeric bounds (`max_tokens` `100--100,000`, `max_time_ms` `100--120,000`, `max_retries` `0--5`). | Implemented on all `/api/v1/query*` endpoints. |
| **Secret Redaction** | `redact_secrets` masks `gsk_*`, `sk-*`, MongoDB URI credentials, and `Bearer` tokens. Redacted `sanitized_query` is used in logs, MongoDB records, RAG, tools, and downstream LLM prompts. | Implemented in `core/security.py` and `orchestrator.py`. |
| **Prompt Injection Guard** | `detect_prompt_injection` scans for instruction-override, system-prompt extraction, safety-bypass, and `<system>` delimiter patterns; logs `prompt_injection_detected` events and blocks requests when `block_prompt_injection=True`. | Heuristic regex defense; blocking is configurable (off by default). |
| **AST Tool Sandboxing** | `SafeToolExecutor` parses arithmetic via `ast.parse(..., mode="eval")` and permits only allowlisted operators, constants, and math functions; rejects arbitrary calls, attributes, and huge exponents (`|exp| > 1000`). | Implemented; prevents arbitrary code execution. |
| **Upload Validation** | Rejects unsupported extensions (only `.txt`, `.md`, `.csv`, `.json`, `.pdf`, `.docx` allowed), enforces `max_upload_size_mb` (`10 MB`, HTTP `413`), and rejects empty/unextractable files (HTTP `400`). | Implemented in `api/router.py`. |
| **Request Timeouts** | `asyncio.wait_for(..., timeout=settings.request_timeout_seconds)` wraps `/api/v1/query` (`504` on timeout) and `/query/start` background tasks (`failed` record). | Implemented (`request_timeout_seconds=60`). |
| **Rate Limiting** | Sliding-window per-IP middleware (`60` requests/min default from `settings.rate_limit_per_minute`) returns HTTP `429` on `/query`, `/query/start`, and `/benchmarks/run` (skipped inside `pytest`). | In-memory single-process limiter; not distributed across multi-worker pods. |
| **Persistence & Local Fallback** | MongoDB Atlas primary persistence across 11 collections (`executions`, `execution_graphs`, `execution_events`, `routing_decisions`, `model_usage`, `confidence_evaluations`, `escalation_events`, `computational_budgets`, `documents`, `document_chunks`, `benchmarks`, `rag_evaluations`, `recovery_events`, `system_settings`). When offline, persists atomically to `backend/data/local_fallback_store.json` and exposes `POST /api/v1/system/reconnect-db`. | Implemented; fallback does not auto-backfill into MongoDB on reconnect. |
| **Bounded In-Memory Caches** | `_ASYNC_RESULTS` (`OrderedDict`) and `event_bus._mem_events` are capped at `200` execution entries in RAM. | Implemented to prevent unbounded memory growth. |
| **Retries & Circuit Breaker** | `execute_with_recovery` performs bounded exponential backoff + jitter on transient Groq errors; `CircuitBreaker` opens after `3` consecutive failures with `30s` reset probe. | Implemented in `recovery/handler.py`. |
| **Authentication / RBAC** | Endpoints (`DELETE /executions/{id}`, `PUT /config`, `DELETE /documents/{id}`) do not enforce user login or admin API tokens. | **Not Implemented**; intended for single-tenant demo/local deployment unless placed behind an auth proxy. |

---

## 12. Requirement Compliance Matrix

| Challenge Requirement | NeuroRoute Implementation | Status | Evidence |
|---|---|---|---|
| **1. Dynamic model selection** | `AdaptiveRoutingPolicyEngine.plan` selects `FAST_MODEL` vs `ADVANCED_MODEL` across 4 presets with rejected alternatives | **Implemented** | `backend/app/services/routing/policy_engine.py`, `exec_6271e9d5a1ad`, `exec_8766b223c2fb`, `test_1_2_4_complexity_routing_and_minimal_graph` |
| **2. Conditional retrieval decision** | `HybridComplexityEstimator` triggers `HybridRAGEngine` (`BM25Okapi` + TF-IDF Cosine RRF) only when document grounding is needed | **Implemented** | `backend/app/services/retrieval/rag_engine.py`, `exec_3e41eae52745`, `test_rag_and_evaluation` |
| **3. Modality routing (vision/audio)** | `MultimodalRouter` detects `text`, `image`, `audio`; live Groq Whisper transcription for attached audio bytes; simulated vision adapter | **Experimental** | `backend/app/services/multimodal/router.py`, `exec_66da71429f28` (`is_live_inference=False`), live UI file upload un-wired |
| **4. External tool invocation** | `SafeToolExecutor` performs AST math, CAGR, percentage, and unit conversions conditionally before generation | **Implemented** | `backend/app/services/tools/executor.py`, `exec_0cc8a63c404e`, `test_3_tool_executor_and_verification_failure`, `test_enhanced_tools_security_and_upload_validation` |
| **5. Independent verification** | `VerificationEngine.verify` runs deterministic consistency/grounding checks plus JSON-mode `groq_verification_model` judge | **Implemented** | `backend/app/services/verification/verifier.py`, `exec_3e41eae52745`, `exec_80ad62929185` |
| **6. Computational budget allocation** | `ComputationalBudgetManager` enforces `max_time_ms`, `max_model_calls`, `max_tokens`, `max_cost_usd`, and `max_escalations` | **Implemented** | `backend/app/services/budget/manager.py`, `exec_5b5398a60e4c`, `test_budget_manager_exhaustion` |
| **7. Stopping criteria & escalation** | `EscalationController` terminates on threshold acceptance, budget exhaustion, or escalates low confidence to `ADVANCED_MODEL` | **Implemented** | `backend/app/services/escalation/controller.py`, `exec_bf561826f4db` |
| **8. Dynamic Model/Tool Graph Generation** | `ExecutionDAG` creates minimal per-query topology and stores distinct `planned_graph` and runtime `nodes`/`edges` | **Implemented** | `backend/app/services/graph_engine/dag.py`, `frontend/src/graph/ExecutionGraphView.jsx`, `test_failed_node_representation_in_dag` |
| **9. Cost & latency tracking** | Measured `perf_counter` latencies and Groq usage tokens persisted per execution and model call; cost estimated from configured rates | **Implemented** | `backend/app/services/inference/provider.py`, `GET /api/v1/analytics/overview`, `GET /api/v1/analytics/models` |
| **10. Baseline vs adaptive benchmarking** | `BenchmarkRunner.run` compares fixed `ADVANCED_MODEL` vs adaptive NeuroRoute on identical prompts | **Implemented** | `backend/app/services/benchmarking/runner.py`, `bench_5b6286f663` (`46.04%` latency reduction, `30.51%` token reduction) |

---

## 13. Engineering Challenges and Trade-offs

1. **Orchestration Complexity vs. Static Calls:** Maintaining an async DAG scheduler, SSE event bus, budget tracker, and dual MongoDB/JSON fallback introduces coordination surface area (e.g., race safety between initial `pending` record insertion and final execution upsert, and keeping `rag_engine` hydrated across restarts). NeuroRoute mitigates this via idempotent `execution_id` upserts and startup chunk loading in `main.py` `lifespan`.
2. **Heuristic Complexity Estimator Limits:** The current `HybridComplexityEstimator` blends keyword hits with a 21-sample `LogisticRegression` model. While fast and zero-cost (`< 1 ms`), unusual phrasing without known keywords can misclassify an implicitly hard query as `EASY`, relying on post-generation `ConfidenceEvaluator` + escalation as a safety net.
3. **Verification Cost & Latency Trade-off:** Adding a second LLM call (`VERIFICATION_MODEL`) roughly doubles inference latency and token spend on verified queries (seen in `exec_80ad62929185`: `1892.06 ms` / `526` tokens vs `exec_6271e9d5a1ad`: `1353.12 ms` / `311` tokens for the same query without verification). NeuroRoute scopes verification selectively to `COMPLEX` tasks, RAG-grounded answers, or explicit `quality_priority` mode.
4. **Lexical vs. Semantic Retrieval:** Skipping heavy dense neural embedding models at startup keeps container footprint low and indexing instantaneous, at the cost of zero semantic synonym matching when vocabulary differs between query and uploaded documents.
5. **External Dependency Coupling:** Live inference depends on Groq API availability and MongoDB Atlas IP network access. When Atlas rejects connections (e.g., TLS alerts on un-whitelisted dynamic IPs), NeuroRoute preserves continuity via `local_fallback_store.json`, though fallback data remains local rather than automatically syncing back into Atlas upon reconnection.
6. **Multimodal Parity:** While `MultimodalRouter` supports live Groq Whisper transcription at the backend, `LiveExecutionPage.jsx` currently exposes a modality dropdown without native browser image/audio file upload controls, and image vision remains simulated (`is_live=False`).
7. **Evaluation Methodology:** Because automated confidence relies on lexical overlap, word-count completeness, and evidence presence, concise accurate answers can score slightly lower than verbose answers in automated benchmarks until human or LLM-rubric ground-truthing is added.

---

## 14. Future Improvements

Separating **current implementation** from **planned roadmap**, realistic next engineering iterations include:

1. **Calibrated Confidence Estimation:** Replace uncalibrated lexical weights with provider token log-probabilities (where exposed), semantic self-consistency sampling, or regression calibration fitted on labeled correctness datasets.
2. **Dense Semantic Embeddings in RAG:** Wire `sentence-transformers` + `faiss-cpu` (already listed in `requirements.txt`) into `HybridRAGEngine` alongside `BM25Okapi` to achieve true lexical + neural dense RRF fusion.
3. **Feedback-Driven Routing Optimization:** Use recorded `executions` and `benchmarks` telemetry (historical latency, failure rates, escalation frequency per complexity bucket) to dynamically adjust routing thresholds instead of static `35.0`/`65.0` cutoffs.
4. **Multi-Provider & Live Pricing Sync:** Extend `GroqProviderService` behind a unified provider interface supporting fallback providers and dynamic pricing tables rather than configured per-1K constants.
5. **End-to-End Vision & Audio UI:** Wire vision-capable models and browser audio/image file uploaders into `LiveExecutionPage.jsx` so multimodal DAG nodes perform live perception end to end.
6. **Production Observability & Access Control:** Export OpenTelemetry spans (`opentelemetry-api`/`sdk` already in `requirements.txt`) to an OTLP collector, replace single-process rate limiting with Redis-backed throttling, and add API-key/OAuth authentication on mutating endpoints.

---

## 15. Conclusion

NeuroRoute addresses the core limitation of fixed-model AI pipelines not by wrapping a simple `if/else` model switcher around a chat prompt, but by treating every inference request as a **dynamic computational planning problem**:

1. **Before execution**, it estimates task structure (`HybridComplexityEstimator`), enforces user budgets and execution policies (`AdaptiveRoutingPolicyEngine`), logs why rejected models were skipped, and constructs a minimal tailored `ExecutionDAG`.
2. **During execution**, it runs only necessary retrieval, deterministic tool, and inference nodes in topological order with bounded retries, circuit breakers, timeouts, and live SSE observability.
3. **After execution**, it checks confidence heuristics and verification verdicts—expanding the runtime graph via escalation only when warranted and affordable—and persists the complete trace for replay and empirical baseline benchmarking.

Every architectural choice, heuristic limitation, and experimental boundary is surfaced explicitly in code, telemetry, and tests (`10` passing backend `pytest` cases, `4` passing frontend `vitest` cases, and verified live Groq + MongoDB Atlas execution records), providing a transparent, verifiable foundation for adaptive AI inference orchestration.
