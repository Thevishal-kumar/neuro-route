from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class BudgetConfig(BaseModel):
    max_time_ms: float = Field(default=15000.0, ge=100.0, le=120000.0)
    max_model_calls: int = Field(default=4, ge=1, le=20)
    max_tokens: int = Field(default=6000, ge=100, le=100000)
    max_cost_usd: float = Field(default=0.10, ge=0.0001, le=10.0)
    max_escalations: int = Field(default=2, ge=0, le=5)
    max_parallel: int = Field(default=3, ge=1, le=10)


class ConfidenceThresholds(BaseModel):
    accept_threshold: float = Field(default=75.0, ge=0.0, le=100.0)
    verify_threshold: float = Field(default=55.0, ge=0.0, le=100.0)


class QueryRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=20000)
    modality: Optional[str] = Field(default=None, description="text, image, or audio")
    document_ids: List[str] = Field(default_factory=list)
    budget: Optional[BudgetConfig] = None
    thresholds: Optional[ConfidenceThresholds] = None
    policy_preset: str = Field(
        default="balanced",
        description="speed_priority, balanced, quality_priority, or token_economy",
    )
    force_low_confidence_demo: bool = Field(
        default=False,
        description="Controlled demo flag to trigger low-confidence escalation",
    )
    image_base64: Optional[str] = None
    audio_base64: Optional[str] = None


class ComplexityResult(BaseModel):
    complexity_score: float
    complexity_level: str
    reasoning_requirements: List[str]
    retrieval_required: bool
    tool_required: bool
    verification_required: bool
    multimodal_required: bool = False
    recommended_budget: Dict[str, Any]
    features: Dict[str, Any] = Field(default_factory=dict)
    explanation: str


class RejectedAlternative(BaseModel):
    model: str
    reason: str
    decision_label: str = "Ranked lower"


class CandidateEvaluationSchema(BaseModel):
    candidate_id: str
    label: str
    category: str = "model"
    model: str
    role: str
    eligible: bool
    meets_requirements: bool
    suitability_score: Optional[float] = None
    is_suitability_heuristic: bool = True
    decision_label: str
    reasons: List[str] = Field(default_factory=list)
    score_breakdown: Dict[str, Any] = Field(default_factory=dict)
    estimated_latency_ms: Optional[float] = None
    estimated_cost_per_1k_usd: Optional[float] = None
    is_estimate: bool = True


class RoutingPlan(BaseModel):
    selected_model: str
    model_tier: str
    strategy: str = "balanced"
    retrieval_required: bool
    tool_required: bool
    verification_required: bool
    multimodal_required: bool
    reasons: List[str] = Field(default_factory=list)
    models_considered: List[Dict[str, Any]] = Field(default_factory=list)
    candidate_evaluations: List[CandidateEvaluationSchema] = Field(default_factory=list)
    decision_tree: List[Dict[str, Any]] = Field(default_factory=list)
    decision_breakdown: List[Dict[str, Any]] = Field(default_factory=list)
    selected_pathway_summary: List[str] = Field(default_factory=list)
    rejection_explanations: List[Dict[str, Any]] = Field(default_factory=list)
    rejected_alternatives: List[RejectedAlternative]
    explanation: str
    policy_factors: Dict[str, Any] = Field(default_factory=dict)


class GraphNodeSchema(BaseModel):
    node_id: str
    component_name: str
    component_type: str
    status: str
    dependency_ids: List[str] = Field(default_factory=list)
    latency_ms: float = 0.0
    tokens: int = 0
    estimated_cost_usd: float = 0.0
    input_ref: str = ""
    output_ref: str = ""
    error_details: str = ""


class GraphEdgeSchema(BaseModel):
    source_node: str
    target_node: str
    condition_label: str = ""


class ConfidenceResult(BaseModel):
    confidence_score: float
    relevance_score: float
    completeness_score: float
    evidence_score: float
    consistency_score: float
    verification_status: str
    scoring_method: str = "heuristic_weighted_signals"
    is_calibrated_probability: bool = False
    escalation_threshold: float = 75.0
    low_confidence_reasons: List[str] = Field(default_factory=list)
    explanation: str


class EscalationEventSchema(BaseModel):
    step_number: int
    reason: str
    action_taken: str
    previous_confidence: float
    updated_confidence: float
    improved: bool = False


class BudgetStatusSchema(BaseModel):
    initial: BudgetConfig
    consumed_time_ms: float
    consumed_model_calls: int
    consumed_tokens: int
    consumed_cost_usd: float
    consumed_escalations: int
    remaining_time_ms: float
    remaining_model_calls: int
    remaining_tokens: int
    remaining_cost_usd: float
    exhausted: bool
    exhaustion_reason: str = ""


class QueryResponse(BaseModel):
    execution_id: str
    trace_id: str
    query: str
    modality: str
    complexity: ComplexityResult
    routing_plan: RoutingPlan
    planned_graph: Dict[str, Any] = Field(default_factory=dict)
    node_decisions: List[Dict[str, Any]] = Field(default_factory=list)
    graph_nodes: List[GraphNodeSchema]
    graph_edges: List[GraphEdgeSchema]
    confidence: ConfidenceResult
    verification_result: Dict[str, Any]
    escalation_history: List[EscalationEventSchema]
    budget_status: BudgetStatusSchema
    retrieved_chunks: List[Dict[str, Any]] = Field(default_factory=list)
    tool_outputs: List[Dict[str, Any]] = Field(default_factory=list)
    final_answer: str
    total_latency_ms: float
    total_tokens: int
    estimated_cost_usd: float
    termination_reason: str
    is_live_inference: bool
