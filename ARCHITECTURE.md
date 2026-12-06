# NeuroRoute Architecture (`SNH-AI-02`)

## 1. Overview
NeuroRoute is a self-optimizing AI inference orchestration system that replaces the static `Input -> Model -> Output` pipeline with a dynamic, budget-aware, confidence-gated computational DAG:

```
User Input
    |
    v
Input Normalization (Modality Detection: Text / Image / Audio)
    |
    v
Hybrid Complexity Estimator (Rule-based + TF-IDF/LogisticRegression ML Classifier)
    |
    v
Adaptive Routing Policy Engine (Capability, Cost, Latency, Budget, Health)
    |
    v
Dynamic Execution Graph Generator (DAG with sequential/parallel/conditional nodes)
    |
    +---------------------------+---------------------------+
    |                           |                           |
    v                           v                           v
Lightweight / Advanced      Hybrid RAG Engine           Tool Engine
Model Provider              (BM25 + Dense + Rerank)     (Calculator, Safe Python)
    |                           |                           |
    +---------------------------+---------------------------+
                                |
                                v
                        Response Generator
                                |
                                v
                        Confidence Engine
                                |
                       +--------+--------+
                       |                 |
                    Accept            Escalate
                       |                 |
                       |                 v
                       |        Escalation Controller
                       |        (Budget-checked retry:
                       |         RAG / Advanced / Verify)
                       |                 |
                       +--------+--------+
                                |
                                v
                          Final Output
                                |
                                v
                  Execution Analytics & SQLite Persistence
```

## 2. Core Subsystems
1. **Input Processing Layer** (`app/services/multimodal/`): Normalizes text, detects image/audio payloads, and routes to vision/transcription adapters.
2. **Query Complexity Estimator** (`app/services/complexity/`): Hybrid heuristic + trained scikit-learn classifier returning `EASY`, `MEDIUM`, or `COMPLEX` with explainable feature breakdown.
3. **Adaptive Routing Policy Engine** (`app/services/routing/`): Scores candidate models and components against complexity, cost, latency, context window, and availability; records selected and rejected alternatives.
4. **Dynamic Execution Graph Generator** (`app/services/graph_engine/`): Builds and executes a directed acyclic graph (DAG) with topological ordering, parallel branch support, per-node timing/token/cost tracking, and dynamic node insertion on escalation.
5. **Model Provider Layer** (`app/services/inference/`): Unified async interface for OpenAI, Anthropic, Gemini, and deterministic/simulated demo mode when API keys are absent.
6. **Retrieval & Knowledge Layer** (`app/services/retrieval/`): PDF/DOCX/TXT ingestion, chunking, BM25 + dense vector index, hybrid RRF fusion, and cross-encoder/semantic reranking.
7. **Tool Execution Layer** (`app/services/tools/`): Safe AST-validated calculator and restricted Python math/data sandbox with strict timeouts.
8. **Confidence & Verification Engine** (`app/services/confidence/`, `app/services/verification/`): Multi-signal calibrated confidence scoring (relevance, completeness, consistency, evidence, tool success) + independent verifier.
9. **Escalation Controller & Budget Manager** (`app/services/escalation/`, `app/services/budget/`): Enforces hard limits on time, model calls, tokens, cost, and escalation attempts; terminates safely with explicit explanations.
10. **Observability & Benchmarking** (`app/services/monitoring/`, `app/services/benchmarking/`): OpenTelemetry-compatible trace IDs, SQLite persistence, and 100+ query Baseline vs. NeuroRoute benchmark suite.
