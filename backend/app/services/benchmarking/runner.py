import statistics
import time
import uuid
from typing import Any, Dict, List, Optional

from app.core.config import get_settings
from app.database.repository import repository
from app.services.complexity.estimator import HybridComplexityEstimator
from app.services.confidence.evaluator import ConfidenceEvaluator
from app.services.inference.provider import GroqProviderService
from app.services.routing.policy_engine import AdaptiveRoutingPolicyEngine
from app.services.tools.executor import SafeToolExecutor


def generate_benchmark_dataset() -> List[Dict[str, Any]]:
    """Generates labelled benchmark queries across categories."""
    return [
        {"id": "q_001", "category": "simple_factual", "query": "What is object-oriented programming?"},
        {"id": "q_002", "category": "simple_factual", "query": "What does DNS stand for?"},
        {"id": "q_003", "category": "math_tool", "query": "Calculate the compound annual growth rate from 10,000 to 16,000 over 4 years."},
        {"id": "q_004", "category": "math_tool", "query": "Calculate 125 * 48."},
        {"id": "q_005", "category": "medium_reasoning", "query": "Compare REST and gRPC for backend microservices."},
        {"id": "q_006", "category": "programming", "query": "Explain binary search time complexity."},
        {"id": "q_007", "category": "complex_design", "query": "Design a scalable multi-tenant SaaS backend with authentication, caching, database isolation, and fault tolerance."},
        {"id": "q_008", "category": "complex_design", "query": "Architect a real-time fraud detection pipeline with sub-50ms p99 latency."},
    ]


class BenchmarkRunner:
    """Runs genuine Baseline (always GROQ_ADVANCED_MODEL) vs NeuroRoute (adaptive) benchmarks."""

    def __init__(self) -> None:
        self.estimator = HybridComplexityEstimator()
        self.router = AdaptiveRoutingPolicyEngine()
        self.provider = GroqProviderService()
        self.tool_executor = SafeToolExecutor()
        self.confidence = ConfidenceEvaluator()
        self.settings = get_settings()

    async def run(
        self,
        limit: int = 8,
        custom_prompts: Optional[List[str]] = None,
        repeats: int = 1,
        policy_preset: str = "balanced",
    ) -> Dict[str, Any]:
        if custom_prompts:
            dataset = [{"id": f"custom_{i+1}", "category": "custom", "query": p} for i, p in enumerate(custom_prompts)]
        else:
            dataset = generate_benchmark_dataset()[:limit]

        benchmark_id = f"bench_{uuid.uuid4().hex[:10]}"

        base_latencies: List[float] = []
        nr_latencies: List[float] = []
        base_tokens: List[int] = []
        nr_tokens: List[int] = []
        base_in_tok = 0
        base_out_tok = 0
        nr_in_tok = 0
        nr_out_tok = 0
        base_calls = 0
        nr_calls = 0
        base_retries = 0
        nr_retries = 0
        base_cost = 0.0
        nr_cost = 0.0
        base_success = 0
        nr_success = 0
        base_quals: List[float] = []
        nr_quals: List[float] = []
        is_live = False
        per_prompt: List[Dict[str, Any]] = []

        for _ in range(max(1, repeats)):
            for item in dataset:
                q = item["query"]

                # 1. Baseline mode: always GROQ_ADVANCED_MODEL
                t0 = time.perf_counter()
                b_err = ""
                try:
                    b_res = await self.provider.generate(
                        model_name=self.settings.groq_advanced_model,
                        prompt=q,
                    )
                    b_lat = round((time.perf_counter() - t0) * 1000.0, 2)
                    b_tok = b_res["total_tokens"]
                    base_in_tok += b_res.get("input_tokens", 0)
                    base_out_tok += b_res.get("output_tokens", 0)
                    base_cost += b_res.get("cost_usd", 0.0)
                    base_retries += int(b_res.get("retries", 0))
                    is_live = is_live or bool(b_res.get("is_live", False))
                    base_success += 1
                    b_conf = self.confidence.evaluate(q, b_res["text"], [], []).confidence_score
                except Exception as exc:
                    b_lat = round((time.perf_counter() - t0) * 1000.0, 2)
                    b_tok = 0
                    b_conf = 0.0
                    b_err = str(exc)
                base_latencies.append(b_lat)
                base_tokens.append(b_tok)
                base_calls += 1
                base_quals.append(b_conf)

                # 2. NeuroRoute adaptive mode
                t1 = time.perf_counter()
                nr_err = ""
                try:
                    comp = self.estimator.estimate(q)
                    plan = self.router.plan(comp, policy_preset=policy_preset)
                    tool_out = [self.tool_executor.execute(q)] if plan.tool_required else []
                    nr_res = await self.provider.generate(
                        model_name=plan.selected_model,
                        prompt=q,
                        tool_outputs=tool_out,
                    )
                    nr_lat = round((time.perf_counter() - t1) * 1000.0, 2)
                    nr_tok = nr_res["total_tokens"]
                    nr_in_tok += nr_res.get("input_tokens", 0)
                    nr_out_tok += nr_res.get("output_tokens", 0)
                    nr_cost += nr_res.get("cost_usd", 0.0)
                    nr_retries += int(nr_res.get("retries", 0))
                    is_live = is_live or bool(nr_res.get("is_live", False))
                    nr_success += 1
                    nr_conf = self.confidence.evaluate(q, nr_res["text"], [], tool_out).confidence_score
                    sel_model = plan.selected_model
                except Exception as exc:
                    nr_lat = round((time.perf_counter() - t1) * 1000.0, 2)
                    nr_tok = 0
                    nr_conf = 0.0
                    sel_model = "failed"
                    nr_err = str(exc)
                nr_latencies.append(nr_lat)
                nr_tokens.append(nr_tok)
                nr_calls += 1
                nr_quals.append(nr_conf)

                row_entry = {
                    "query_id": item["id"],
                    "query": q,
                    "baseline_latency_ms": b_lat,
                    "neuroroute_latency_ms": nr_lat,
                    "baseline_tokens": b_tok,
                    "neuroroute_tokens": nr_tok,
                    "baseline_quality": b_conf,
                    "neuroroute_quality": nr_conf,
                    "selected_model": sel_model,
                }
                if b_err or nr_err:
                    row_entry["error"] = "; ".join(e for e in (b_err, nr_err) if e)
                per_prompt.append(row_entry)

        total_runs = len(dataset) * max(1, repeats)
        b_avg_lat = round(statistics.mean(base_latencies), 2) if base_latencies else 0.0
        nr_avg_lat = round(statistics.mean(nr_latencies), 2) if nr_latencies else 0.0
        lat_red = round(((b_avg_lat - nr_avg_lat) / b_avg_lat) * 100.0, 2) if b_avg_lat > 0 else 0.0

        b_tot_tok = sum(base_tokens)
        nr_tot_tok = sum(nr_tokens)
        tok_red = round(((b_tot_tok - nr_tot_tok) / b_tot_tok) * 100.0, 2) if b_tot_tok > 0 else 0.0

        call_red = round(((base_calls - nr_calls) / base_calls) * 100.0, 2) if base_calls > 0 else 0.0

        b_sr = round((base_success / max(1, total_runs)) * 100.0, 2)
        nr_sr = round((nr_success / max(1, total_runs)) * 100.0, 2)
        b_avg_q = round(statistics.mean(base_quals), 2) if base_quals else 0.0
        nr_avg_q = round(statistics.mean(nr_quals), 2) if nr_quals else 0.0

        summary = {
            "benchmark_id": benchmark_id,
            "mode": "live_groq" if is_live else "simulated_demo",
            "config_snapshot": {
                "baseline_model": self.settings.groq_advanced_model,
                "fast_model": self.settings.groq_fast_model,
                "advanced_model": self.settings.groq_advanced_model,
                "verification_model": self.settings.groq_verification_model,
                "policy_preset": policy_preset,
                "repeats": max(1, repeats),
            },
            "metric_classification": {
                "measured": ["latency_ms", "input_tokens", "output_tokens", "total_tokens", "model_calls", "success_rate_pct"],
                "estimated": ["est_cost_usd", "avg_quality (heuristic)"],
                "unavailable": ["human_annotated_accuracy"],
            },
            "total_queries": total_runs,
            "repeats": max(1, repeats),
            "baseline_avg_latency_ms": b_avg_lat,
            "neuroroute_avg_latency_ms": nr_avg_lat,
            "baseline_latency_std": round(statistics.stdev(base_latencies), 2) if len(base_latencies) > 1 else 0.0,
            "neuroroute_latency_std": round(statistics.stdev(nr_latencies), 2) if len(nr_latencies) > 1 else 0.0,
            "latency_reduction_pct": lat_red,
            "baseline_total_tokens": b_tot_tok,
            "neuroroute_total_tokens": nr_tot_tok,
            "baseline_input_tokens": base_in_tok,
            "baseline_output_tokens": base_out_tok,
            "neuroroute_input_tokens": nr_in_tok,
            "neuroroute_output_tokens": nr_out_tok,
            "token_reduction_pct": tok_red,
            "baseline_model_calls": base_calls,
            "neuroroute_model_calls": nr_calls,
            "model_call_reduction_pct": call_red,
            "baseline_retries": base_retries,
            "neuroroute_retries": nr_retries,
            "baseline_est_cost_usd": round(base_cost, 6),
            "neuroroute_est_cost_usd": round(nr_cost, 6),
            "baseline_success_rate_pct": b_sr,
            "neuroroute_success_rate_pct": nr_sr,
            "success_rate_diff_pct": round(nr_sr - b_sr, 2),
            "baseline_avg_quality": b_avg_q,
            "neuroroute_avg_quality": nr_avg_q,
            "quality_diff": round(nr_avg_q - b_avg_q, 2),
            "quality_warning": (nr_avg_q - b_avg_q) < -5.0,
            "per_prompt": per_prompt,
        }

        await repository.save_benchmark(summary)
        return summary
