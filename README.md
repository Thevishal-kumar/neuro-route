# NeuroRoute — Self-Optimizing AI Inference Architecture (`SNH-AI-02`)

NeuroRoute is an explainable, observable, and self-optimizing AI inference control plane backed by **FastAPI**, **Groq API**, **MongoDB**, and **React + React Flow**.

## Key Capabilities
- **Explainable Adaptive Routing**: Hybrid heuristic + TF-IDF LogisticRegression complexity estimation, auditable decision trees, and a "Why Not Another Model?" comparison panel.
- **Automatic Failure Recovery**: Bounded exponential backoff + jitter (`app/services/recovery/handler.py`), per-service circuit breaker, and persistent `recovery_events` logging without silent provider switching.
- **Execution History & Replay**: Search/filter persisted executions, step-by-step Play/Pause/Forward/Backward replay from `execution_events`, and side-by-side execution comparison.
- **Live Interactive Execution Graph**: React Flow DAG with clickable nodes (source file, Python function, connections, duration, tokens), Data Flow Edge Inspector, API Trace, and Timeline.
- **RAG Explorer & Quality Evaluation**: PDF/DOCX/TXT ingestion, BM25 + TF-IDF Cosine + RRF retrieval, and Recall@K / MRR evaluation.
- **Baseline vs. Adaptive Benchmark Lab**: Compares fixed `GROQ_ADVANCED_MODEL` baseline vs. NeuroRoute adaptive mode on latency, tokens, model calls, and quality.
- **Reliability & Security Monitoring**: Secret redaction (`app/core/security.py`), prompt-injection flagging, and event filtering.

## Environment Variables (`backend/.env`)
```env
MONGODB_URI=mongodb://localhost:27017
MONGODB_DATABASE=neuro_route
GROQ_API_KEY=your_groq_api_key
GROQ_FAST_MODEL=openai/gpt-oss-20b
GROQ_ADVANCED_MODEL=openai/gpt-oss-120b
GROQ_VERIFICATION_MODEL=openai/gpt-oss-120b
```

## Setup & Execution
### Backend
```powershell
cd d:\SpectoV\neuro-route\backend
.\.venv\Scripts\uvicorn.exe app.main:app --reload --port 8000
```

### Frontend
```powershell
cd d:\SpectoV\neuro-route\frontend
npm run dev
```

### Automated Tests
```powershell
cd d:\SpectoV\neuro-route\backend
.\.venv\Scripts\python.exe -m pytest -v --cov=app tests/test_neuroroute.py
```
