import re
from typing import Dict, List, Tuple
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from app.schemas.api_schemas import ComplexityResult

_TRAINING_DATA: List[Tuple[str, str]] = [
    ("What is Python?", "EASY"),
    ("What is object-oriented programming?", "EASY"),
    ("Convert 10 kilometres to metres.", "EASY"),
    ("Define HTTP status code 404.", "EASY"),
    ("What is the capital of France?", "EASY"),
    ("Explain what a variable is in programming.", "EASY"),
    ("What does DNS stand for?", "EASY"),
    ("Calculate 25 * 48.", "EASY"),
    ("Explain JWT authentication with an example.", "MEDIUM"),
    ("Compare REST and GraphQL APIs.", "MEDIUM"),
    ("Summarize the uploaded document.", "MEDIUM"),
    ("Explain how binary search works with time complexity.", "MEDIUM"),
    ("Compare the authentication mechanisms described in these documents.", "MEDIUM"),
    ("Calculate the compound annual growth rate from 10,000 to 16,000 over four years.", "MEDIUM"),
    ("Write a Python function to detect cycles in a linked list.", "MEDIUM"),
    ("Design a scalable microservices architecture for an e-commerce platform.", "COMPLEX"),
    ("Design a scalable multi-tenant SaaS backend with authentication, caching, database isolation, and fault tolerance.", "COMPLEX"),
    ("Analyze several documents and identify contradictions across compliance policies.", "COMPLEX"),
    ("Debug a distributed race condition across Kafka consumers and PostgreSQL transactions.", "COMPLEX"),
    ("Evaluate trade-offs between Raft and Paxos for geo-replicated consensus.", "COMPLEX"),
    ("Architect a real-time fraud detection pipeline with sub-50ms p99 latency.", "COMPLEX"),
]


class HybridComplexityEstimator:
    """Combines deterministic rule-based heuristics with a lightweight TF-IDF + LogisticRegression classifier."""

    def __init__(self) -> None:
        texts = [t for t, _ in _TRAINING_DATA]
        labels = [lbl for _, lbl in _TRAINING_DATA]
        self.vectorizer = TfidfVectorizer(ngram_range=(1, 2), max_features=500)
        X = self.vectorizer.fit_transform(texts)
        self.classifier = LogisticRegression(max_iter=500, random_state=42)
        self.classifier.fit(X, labels)

    def estimate(
        self,
        query: str,
        modality: str = "text",
        has_documents: bool = False,
    ) -> ComplexityResult:
        q_lower = query.lower().strip()
        words = re.findall(r"\b\w+\b", q_lower)
        word_count = len(words)

        # Rule-based feature extraction
        reasoning_keywords = [
            "design", "architect", "scalable", "distributed", "trade-off", "tradeoff",
            "compare", "analyze", "contradiction", "debug", "fault tolerance",
            "multi-tenant", "isolation", "consensus", "optimize", "evaluate",
        ]
        tool_keywords = [
            "calculate", "compute", "cagr", "compound annual", "percentage",
            "sum", "average", "convert", "sqrt", "equation", "solve", "formula",
        ]
        retrieval_keywords = [
            "document", "documents", "uploaded", "pdf", "docx", "file",
            "these docs", "according to", "in the text", "summarize", "compare the",
        ]

        reasoning_hits = [kw for kw in reasoning_keywords if kw in q_lower]
        tool_hits = [kw for kw in tool_keywords if kw in q_lower]
        retrieval_hits = [kw for kw in retrieval_keywords if kw in q_lower]

        has_math_expr = bool(re.search(r"\d+\s*[\+\-\*\/\^]\s*\d+", q_lower))
        subproblem_count = max(1, q_lower.count(" and ") + q_lower.count(",") + 1)

        # ML classifier prediction
        X_q = self.vectorizer.transform([query])
        ml_probs = self.classifier.predict_proba(X_q)[0]
        classes = list(self.classifier.classes_)
        prob_map = {c: float(p) for c, p in zip(classes, ml_probs)}

        # Heuristic score (0 - 100)
        score = 15.0
        score += min(25.0, word_count * 0.8)
        score += min(30.0, len(reasoning_hits) * 12.0)
        score += min(15.0, (subproblem_count - 1) * 6.0)
        if has_documents or retrieval_hits:
            score += 12.0
        if modality in ("image", "audio"):
            score += 15.0
        # Blend with ML probability for COMPLEX/MEDIUM
        ml_boost = prob_map.get("COMPLEX", 0.0) * 25.0 + prob_map.get("MEDIUM", 0.0) * 10.0
        score = min(100.0, round(0.7 * score + 0.3 * (20.0 + ml_boost * 2.5), 1))

        if score >= 65.0:
            level = "COMPLEX"
        elif score >= 35.0:
            level = "MEDIUM"
        else:
            level = "EASY"

        retrieval_required = bool(has_documents or retrieval_hits)
        tool_required = bool(tool_hits or has_math_expr)
        multimodal_required = modality in ("image", "audio")
        verification_required = level == "COMPLEX" or (level == "MEDIUM" and retrieval_required)

        reasoning_requirements: List[str] = []
        if reasoning_hits:
            reasoning_requirements.append("multi_step_synthesis")
        if retrieval_required:
            reasoning_requirements.append("document_grounding")
        if tool_required:
            reasoning_requirements.append("deterministic_computation")
        if multimodal_required:
            reasoning_requirements.append(f"{modality}_perception")
        if not reasoning_requirements:
            reasoning_requirements.append("direct_recall")

        recommended_budget: Dict[str, object] = {
            "EASY": {"max_time_ms": 5000, "max_model_calls": 2, "max_tokens": 1500, "max_cost_usd": 0.01},
            "MEDIUM": {"max_time_ms": 12000, "max_model_calls": 3, "max_tokens": 4000, "max_cost_usd": 0.04},
            "COMPLEX": {"max_time_ms": 25000, "max_model_calls": 5, "max_tokens": 8000, "max_cost_usd": 0.15},
        }[level]

        features = {
            "word_count": word_count,
            "subproblem_count": subproblem_count,
            "reasoning_hits": reasoning_hits,
            "tool_hits": tool_hits,
            "retrieval_hits": retrieval_hits,
            "has_math_expr": has_math_expr,
            "ml_probabilities": {k: round(v, 3) for k, v in prob_map.items()},
        }

        explanation = (
            f"Classified as {level} (score={score}/100) based on {word_count} words, "
            f"{subproblem_count} subproblem(s), reasoning signals={reasoning_hits or 'none'}, "
            f"retrieval={retrieval_required}, tool={tool_required}, multimodal={multimodal_required}."
        )

        return ComplexityResult(
            complexity_score=score,
            complexity_level=level,
            reasoning_requirements=reasoning_requirements,
            retrieval_required=retrieval_required,
            tool_required=tool_required,
            verification_required=verification_required,
            multimodal_required=multimodal_required,
            recommended_budget=recommended_budget,
            features=features,
            explanation=explanation,
        )
