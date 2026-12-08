import React, { useEffect, useMemo, useState } from 'react';
import { ChevronDown, ChevronRight, Cpu } from 'lucide-react';
import { Card, EmptyState, MetricStrip, PageHeader, StatusBadge } from '../components/ui';

const ROLE_LABELS = {
  FAST_MODEL: 'Fast Model',
  ADVANCED_MODEL: 'Advanced Model',
  VERIFICATION_MODEL: 'Verification Model',
  RETRIEVAL_AUGMENTED: 'RAG Retrieval',
  TOOL_AUGMENTED: 'Deterministic Tool',
};

const RULE_LABELS = {
  complexity_and_policy_check: 'Task Complexity & Policy',
  budget_sufficiency_check: 'Budget Sufficiency',
  rag_and_tool_activation: 'Retrieval & Tool Needs',
  verification_policy_check: 'Verification Requirement',
};

const DECISION_BADGE_STATUS = {
  Selected: 'completed',
  'Ranked lower': 'warning',
  'Not required': 'skipped',
  Ineligible: 'skipped',
  Unavailable: 'unavailable',
  Failed: 'failed',
};

function normalizeExecutionData(result, detail) {
  if (result && result.routing_plan) {
    return {
      source: 'live',
      executionId: result.execution_id || '',
      query: result.query || result.routing_plan?.query || '',
      modality: result.modality || 'text',
      complexity: result.complexity || {},
      routing: result.routing_plan || {},
      plannedGraph: result.planned_graph || null,
      nodeDecisions: result.node_decisions || [],
      graphNodes: result.graph_nodes || [],
      confidence: result.confidence || null,
      verification: result.verification_result || null,
      escalations: result.escalation_history || [],
      budget: result.budget_status || null,
      latencyMs: result.total_latency_ms,
      promptTokens: undefined,
      completionTokens: undefined,
      totalTokens: result.total_tokens,
      estimatedCostUsd: result.estimated_cost_usd,
      terminationReason: result.termination_reason,
      isLiveInference: result.is_live_inference,
    };
  }
  if (detail && detail.execution) {
    const ex = detail.execution;
    const rt = detail.routing || {
      selected_model: ex.selected_model || 'unavailable',
      strategy: ex.routing_policy || 'balanced',
      retrieval_required: (ex.components_used || []).includes('rag'),
      tool_required: (ex.components_used || []).includes('tool'),
      verification_required: (ex.components_used || []).includes('verifier'),
      explanation: ex.error_message || `Execution terminated with status '${ex.status}'.`,
      reasons: [],
      models_considered: [],
      candidate_evaluations: [],
      decision_tree: [],
      policy_factors: {
        complexity_level: ex.complexity_level,
        complexity_score: ex.complexity_score,
        policy_preset: ex.routing_policy || 'balanced',
      },
    };
    const comp = ex.complexity_details || {
      complexity_level: ex.complexity_level || rt.policy_factors?.complexity_level || 'UNKNOWN',
      complexity_score: ex.complexity_score ?? rt.policy_factors?.complexity_score ?? 0,
      reasoning_requirements: [],
      retrieval_required: Boolean(rt.retrieval_required),
      tool_required: Boolean(rt.tool_required),
      verification_required: Boolean(rt.verification_required),
    };
    return {
      source: 'persisted',
      executionId: ex.execution_id || '',
      query: ex.query || rt.query || '',
      modality: ex.modality || 'text',
      complexity: comp,
      routing: rt,
      plannedGraph: detail.planned_graph || null,
      nodeDecisions: detail.node_decisions || [],
      graphNodes: detail.nodes || [],
      confidence: detail.confidence || null,
      verification: ex.verification_result || null,
      escalations: detail.escalations || [],
      budget: detail.budget || null,
      latencyMs: ex.total_latency_ms,
      promptTokens: ex.prompt_tokens,
      completionTokens: ex.completion_tokens,
      totalTokens: ex.total_tokens,
      estimatedCostUsd: ex.estimated_cost_usd,
      terminationReason: ex.termination_reason,
      isLiveInference: ex.is_live_inference,
    };
  }
  return null;
}

export default function RoutingIntelligencePage({
  result,
  decisions = [],
  executions = [],
  benchmarks = [],
  onSelectExecutionDetail,
}) {
  const [selectedRule, setSelectedRule] = useState(null);
  const [expandedCandidate, setExpandedCandidate] = useState(null);
  const [showDecisionSteps, setShowDecisionSteps] = useState(false);
  const [inspectedDetail, setInspectedDetail] = useState(null);
  const [loadingExecId, setLoadingExecId] = useState('');

  // Reset historical inspection override when a new live execution finishes
  useEffect(() => {
    if (result?.execution_id) {
      setInspectedDetail(null);
    }
  }, [result?.execution_id]);

  // Auto-load latest persisted execution when opening Routing Intelligence without an active Live Execution result
  useEffect(() => {
    if (result || inspectedDetail || !executions.length || !onSelectExecutionDetail) return;
    const latestId = executions[0]?.execution_id;
    if (!latestId) return;
    let cancelled = false;
    setLoadingExecId(latestId);
    onSelectExecutionDetail(latestId)
      .then((detail) => {
        if (!cancelled && detail) setInspectedDetail(detail);
      })
      .catch(() => {})
      .finally(() => {
        if (!cancelled) setLoadingExecId('');
      });
    return () => {
      cancelled = true;
    };
  }, [result, inspectedDetail, executions, onSelectExecutionDetail]);

  const active = useMemo(
    () => normalizeExecutionData(inspectedDetail ? null : result, inspectedDetail) || normalizeExecutionData(result, inspectedDetail),
    [result, inspectedDetail]
  );

  const loadExecution = async (executionId) => {
    if (!executionId || !onSelectExecutionDetail) return;
    setLoadingExecId(executionId);
    setSelectedRule(null);
    setExpandedCandidate(null);
    try {
      const detail = await onSelectExecutionDetail(executionId);
      if (detail) setInspectedDetail(detail);
    } finally {
      setLoadingExecId('');
    }
  };

  // Build candidate rows: prefer candidate_evaluations from backend, fallback gracefully to models_considered
  const candidates = useMemo(() => {
    const rt = active?.routing;
    if (!rt) return [];
    if (Array.isArray(rt.candidate_evaluations) && rt.candidate_evaluations.length > 0) {
      return rt.candidate_evaluations;
    }
    return (rt.models_considered || []).map((m, idx) => ({
      candidate_id: `legacy_${idx}`,
      label: m.model,
      category: 'model',
      model: m.model,
      role: m.role,
      eligible: m.status !== 'REJECTED' || m.decision_label !== 'Ineligible',
      meets_requirements: m.status === 'SELECTED',
      suitability_score: m.suitability_score ?? null,
      decision_label:
        m.decision_label ||
        (m.status === 'SELECTED' ? 'Selected' : m.status === 'DEFERRED' ? 'Not required' : 'Ranked lower'),
      reasons: m.reason ? [m.reason] : [],
      score_breakdown: {},
      estimated_latency_ms: null,
      estimated_cost_per_1k_usd: null,
      is_estimate: true,
    }));
  }, [active]);

  const nonSelectedCandidates = useMemo(
    () => candidates.filter((c) => c.decision_label !== 'Selected'),
    [candidates]
  );

  // Find actual benchmark baseline comparison if same prompt was evaluated in Benchmark Lab
  const matchingBenchmarkPrompt = useMemo(() => {
    const q = (active?.query || '').trim().toLowerCase();
    if (!q || !benchmarks.length) return null;
    for (const bm of benchmarks) {
      const summary = bm.summary_json;
      const hit = (summary?.per_prompt || []).find(
        (row) => (row.query || '').trim().toLowerCase() === q
      );
      if (hit) {
        return {
          benchmarkId: bm.benchmark_id,
          mode: summary.mode,
          baselineModel: summary.config_snapshot?.baseline_model || 'Advanced Baseline',
          ...hit,
        };
      }
    }
    return null;
  }, [active, benchmarks]);

  const policyFactors = active?.routing?.policy_factors || {};
  const budgetCfg = active?.budget?.initial || {};
  const plannedNodes = active?.plannedGraph?.nodes || [];
  const actualNodes = active?.graphNodes || [];
  const generatorNode = actualNodes.find((n) => n.node_id === 'generator');
  const promptTokensVal = active?.promptTokens;
  const modelCallsVal = active?.budget?.consumed_model_calls;

  return (
    <div className="space-y-7">
      <PageHeader
        title="Routing Intelligence"
        subtitle="Inspect query requirements, candidate evaluation, budget constraints, and planned vs. actual execution."
        actions={
          executions.length > 0 && onSelectExecutionDetail ? (
            <div className="flex items-center gap-2 text-[12px]">
              {inspectedDetail && result && (
                <button
                  type="button"
                  onClick={() => setInspectedDetail(null)}
                  className="nr-btn-secondary px-2.5 py-1.5"
                >
                  View Latest Run
                </button>
              )}
              <select
                aria-label="Select execution to inspect"
                value={active?.executionId || ''}
                onChange={(e) => loadExecution(e.target.value)}
                disabled={Boolean(loadingExecId)}
                className="nr-input px-2.5 py-1.5 max-w-xs"
              >
                {executions.slice(0, 25).map((ex) => (
                  <option key={ex.execution_id} value={ex.execution_id}>
                    {ex.execution_id} • {ex.complexity_level} • {ex.selected_model}
                  </option>
                ))}
              </select>
            </div>
          ) : null
        }
      />

      {active ? (
        <div className="space-y-8">
          {/* 1. Query Understanding */}
          <section className="space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="text-[14px] font-medium text-[var(--text-primary)]">1. Query Understanding</h2>
              {active.executionId && (
                <span className="font-mono text-[11.5px] text-[var(--text-muted)]">
                  Execution {active.executionId}
                </span>
              )}
            </div>
            <Card className="p-5 space-y-4">
              {active.query && (
                <div>
                  <div className="text-[11px] uppercase tracking-wide text-[var(--text-muted)]">Original Query</div>
                  <p className="text-[13.5px] text-[var(--text-primary)] mt-1 leading-relaxed">{active.query}</p>
                </div>
              )}

              <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-5 gap-4 pt-3 border-t nr-divider text-[12px]">
                <div>
                  <div className="text-[var(--text-muted)]">Complexity</div>
                  <div className="font-medium text-[var(--text-primary)] tabular-nums mt-0.5">
                    {active.complexity.complexity_level || '—'} ({active.complexity.complexity_score ?? '—'}/100)
                  </div>
                </div>
                <div>
                  <div className="text-[var(--text-muted)]">Reasoning Need</div>
                  <div className="font-medium text-[var(--text-primary)] mt-0.5">
                    {(active.complexity.reasoning_requirements || []).join(', ') || 'Direct evaluation'}
                  </div>
                </div>
                <div>
                  <div className="text-[var(--text-muted)]">Retrieval Required</div>
                  <div className="font-medium text-[var(--text-primary)] mt-0.5">
                    {active.routing.retrieval_required ? 'Yes' : 'No'}
                  </div>
                </div>
                <div>
                  <div className="text-[var(--text-muted)]">Tool Required</div>
                  <div className="font-medium text-[var(--text-primary)] mt-0.5">
                    {active.routing.tool_required ? 'Yes' : 'No'}
                  </div>
                </div>
                <div>
                  <div className="text-[var(--text-muted)]">Verification Required</div>
                  <div className="font-medium text-[var(--text-primary)] mt-0.5">
                    {active.routing.verification_required ? 'Yes' : 'No'}
                  </div>
                </div>
              </div>

              <div className="nr-elevated p-3 rounded-md grid grid-cols-2 sm:grid-cols-4 gap-3 text-[12px] tabular-nums">
                <div>
                  <span className="text-[var(--text-muted)]">Policy:</span>{' '}
                  <span className="text-[var(--text-primary)]">{policyFactors.policy_preset || active.routing.strategy || 'balanced'}</span>
                </div>
                <div>
                  <span className="text-[var(--text-muted)]">Max Cost Budget:</span>{' '}
                  <span className="text-[var(--text-primary)]">${budgetCfg.max_cost_usd ?? policyFactors.budget_max_cost_usd ?? '—'}</span>
                </div>
                <div>
                  <span className="text-[var(--text-muted)]">Token Budget:</span>{' '}
                  <span className="text-[var(--text-primary)]">{budgetCfg.max_tokens ?? policyFactors.budget_max_tokens ?? '—'}</span>
                </div>
                <div>
                  <span className="text-[var(--text-muted)]">Time Budget:</span>{' '}
                  <span className="text-[var(--text-primary)]">{budgetCfg.max_time_ms ?? policyFactors.budget_max_time_ms ?? '—'} ms</span>
                </div>
              </div>
            </Card>
          </section>

          {/* 2. Candidate Comparison */}
          <section className="space-y-3">
            <div className="flex flex-wrap items-baseline justify-between gap-2">
              <h2 className="text-[14px] font-medium text-[var(--text-primary)]">2. Candidate Comparison</h2>
              <span className="text-[11.5px] text-[var(--text-muted)]">
                Suitability scores are routing heuristics, not probabilities of factual correctness.
              </span>
            </div>
            <Card className="overflow-hidden">
              <div className="overflow-x-auto">
                <table className="w-full text-left text-[12px]">
                  <thead className="bg-[var(--bg-elevated)] text-[var(--text-secondary)] text-[11px] uppercase">
                    <tr>
                      <th className="px-4 py-2.5 font-medium">Candidate</th>
                      <th className="px-4 py-2.5 font-medium">Eligible</th>
                      <th className="px-4 py-2.5 font-medium">Meets Req.</th>
                      <th className="px-4 py-2.5 font-medium text-right">Suitability</th>
                      <th className="px-4 py-2.5 font-medium text-right">Est. Latency / Cost</th>
                      <th className="px-4 py-2.5 font-medium">Decision</th>
                      <th className="px-4 py-2.5 font-medium w-10"></th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[var(--border-subtle)] tabular-nums">
                    {candidates.map((cand) => {
                      const isSel = cand.decision_label === 'Selected' && cand.category === 'model';
                      const isOpen = expandedCandidate === cand.candidate_id;
                      return (
                        <React.Fragment key={cand.candidate_id}>
                          <tr
                            onClick={() => setExpandedCandidate(isOpen ? null : cand.candidate_id)}
                            className="cursor-pointer hover:bg-[var(--bg-hover)] transition-colors"
                            style={
                              isSel
                                ? {
                                    backgroundColor: 'color-mix(in srgb, var(--brand-primary) 7%, transparent)',
                                    boxShadow: 'inset 3px 0 0 var(--brand-primary)',
                                  }
                                : undefined
                            }
                          >
                            <td className="px-4 py-2.5">
                              <div className="font-mono font-medium text-[var(--text-primary)]">{cand.label}</div>
                              <div className="text-[11px] text-[var(--text-muted)]">
                                {ROLE_LABELS[cand.role] || cand.role}
                              </div>
                            </td>
                            <td className="px-4 py-2.5 text-[var(--text-secondary)]">
                              {cand.eligible ? 'Yes' : 'No'}
                            </td>
                            <td className="px-4 py-2.5 text-[var(--text-secondary)]">
                              {cand.meets_requirements ? 'Yes' : 'No'}
                            </td>
                            <td className="px-4 py-2.5 text-right font-medium text-[var(--text-primary)]">
                              {cand.suitability_score !== null && cand.suitability_score !== undefined
                                ? `${cand.suitability_score}/100`
                                : '—'}
                            </td>
                            <td className="px-4 py-2.5 text-right text-[var(--text-secondary)]">
                              {cand.estimated_latency_ms !== null && cand.estimated_latency_ms !== undefined
                                ? `${cand.estimated_latency_ms} ms est.`
                                : 'Unavailable'}
                              {cand.estimated_cost_per_1k_usd !== null && cand.estimated_cost_per_1k_usd !== undefined
                                ? ` / $${cand.estimated_cost_per_1k_usd}/1k`
                                : ''}
                            </td>
                            <td className="px-4 py-2.5">
                              <StatusBadge
                                status={DECISION_BADGE_STATUS[cand.decision_label] || 'pending'}
                                labelOverride={cand.decision_label}
                              />
                            </td>
                            <td className="px-4 py-2.5 text-[var(--text-muted)]">
                              {isOpen ? <ChevronDown className="w-3.5 h-3.5" /> : <ChevronRight className="w-3.5 h-3.5" />}
                            </td>
                          </tr>
                          {isOpen && (
                            <tr className="bg-[var(--bg-elevated)]">
                              <td colSpan={7} className="px-4 py-3 text-[12px] space-y-2">
                                <div className="text-[var(--text-primary)] space-y-1">
                                  {(cand.reasons || []).map((reason, idx) => (
                                    <div key={idx}>• {reason}</div>
                                  ))}
                                </div>
                                {cand.score_breakdown && Object.keys(cand.score_breakdown).length > 0 && (
                                  <div className="flex flex-wrap gap-4 pt-1 text-[11px] text-[var(--text-muted)] font-mono">
                                    {Object.entries(cand.score_breakdown).map(([k, v]) => (
                                      <span key={k}>
                                        {k}: {Array.isArray(v) ? (v.length ? v.join(', ') : 'none') : String(v)}
                                      </span>
                                    ))}
                                  </div>
                                )}
                              </td>
                            </tr>
                          )}
                        </React.Fragment>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </Card>
          </section>

          {/* 3. Selected Pathway & 4. Why Other Candidates Were Not Selected */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <section className="space-y-3">
              <h2 className="text-[14px] font-medium text-[var(--text-primary)]">3. Selected Pathway</h2>
              <Card className="p-5 space-y-3 h-full">
                <div>
                  <div className="text-[11px] uppercase tracking-wide text-[var(--text-muted)]">Selected Primary Model</div>
                  <div className="text-[17px] font-semibold font-mono text-[var(--brand-primary)] mt-0.5">
                    {active.routing.selected_model}
                  </div>
                </div>
                <p className="text-[12.5px] text-[var(--text-secondary)] leading-relaxed">
                  {active.routing.explanation}
                </p>
                <ul className="text-[12px] space-y-1.5 text-[var(--text-primary)] pt-2 border-t nr-divider">
                  {(active.routing.selected_pathway_summary?.length
                    ? active.routing.selected_pathway_summary
                    : active.routing.reasons || []
                  ).map((reason, i) => (
                    <li key={i}>• {reason}</li>
                  ))}
                </ul>
              </Card>
            </section>

            <section className="space-y-3">
              <h2 className="text-[14px] font-medium text-[var(--text-primary)]">4. Why Other Candidates Were Not Selected</h2>
              <Card className="p-5 space-y-3 h-full">
                {nonSelectedCandidates.length ? (
                  <div className="divide-y divide-[var(--border-subtle)] text-[12px]">
                    {nonSelectedCandidates.map((cand) => (
                      <div key={cand.candidate_id} className="py-2.5 first:pt-0 last:pb-0 space-y-1">
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-mono font-medium text-[var(--text-primary)]">{cand.label}</span>
                          <StatusBadge
                            status={DECISION_BADGE_STATUS[cand.decision_label] || 'pending'}
                            labelOverride={cand.decision_label}
                          />
                        </div>
                        <p className="text-[var(--text-secondary)] leading-relaxed">
                          {(cand.reasons || []).join(' ')}
                        </p>
                      </div>
                    ))}
                  </div>
                ) : (
                  <p className="text-[12px] text-[var(--text-muted)]">No alternative candidates were excluded.</p>
                )}
              </Card>
            </section>
          </div>

          {/* 5. Planned vs Actual Execution */}
          <section className="space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="text-[14px] font-medium text-[var(--text-primary)]">5. Planned vs Actual Execution</h2>
              <button
                type="button"
                onClick={() => setShowDecisionSteps((s) => !s)}
                className="flex items-center gap-1 text-[12px] text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
              >
                {showDecisionSteps ? <ChevronDown className="w-3.5 h-3.5" /> : <ChevronRight className="w-3.5 h-3.5" />}
                Inspect Decision Breakdown & Rule Thresholds
              </button>
            </div>

            <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
              <Card className="p-4 space-y-2.5">
                <div className="text-[12px] font-medium text-[var(--text-secondary)] uppercase tracking-wide">
                  Planned Pathway
                </div>
                <div className="divide-y divide-[var(--border-subtle)] text-[12px]">
                  {(plannedNodes.length ? plannedNodes : actualNodes).map((n) => (
                    <div key={n.node_id} className="py-2 flex items-center justify-between gap-2">
                      <span className="text-[var(--text-primary)]">{n.component_name}</span>
                      <span className="font-mono text-[11px] text-[var(--text-muted)]">planned</span>
                    </div>
                  ))}
                  {!plannedNodes.length && !actualNodes.length && (
                    <div className="py-3 text-[var(--text-muted)]">Planned graph unavailable for this payload.</div>
                  )}
                </div>
              </Card>

              <Card className="p-4 space-y-2.5">
                <div className="text-[12px] font-medium text-[var(--text-secondary)] uppercase tracking-wide">
                  Actual Executed Pathway
                </div>
                <div className="divide-y divide-[var(--border-subtle)] text-[12px]">
                  {actualNodes.map((n) => (
                    <div key={n.node_id} className="py-2 flex items-center justify-between gap-2">
                      <div>
                        <span className="text-[var(--text-primary)]">{n.component_name}</span>
                        {n.error_details && (
                          <div className="text-[11px] text-[var(--status-error)]">{n.error_details}</div>
                        )}
                      </div>
                      <div className="flex items-center gap-3 tabular-nums">
                        <span className="text-[11px] text-[var(--text-muted)]">{n.latency_ms ?? 0} ms</span>
                        <StatusBadge status={n.status} />
                      </div>
                    </div>
                  ))}
                  {!actualNodes.length && (
                    <div className="py-3 text-[var(--text-muted)]">Runtime execution nodes unavailable for this payload.</div>
                  )}
                </div>
              </Card>
            </div>

            {showDecisionSteps && (
              <Card className="p-5 space-y-4">
                {Array.isArray(active.routing.decision_breakdown) && active.routing.decision_breakdown.length > 0 && (
                  <div className="space-y-2">
                    <div className="text-[12px] font-medium uppercase tracking-wide text-[var(--text-secondary)]">
                      Decision Sequence
                    </div>
                    <div className="divide-y divide-[var(--border-subtle)] text-[12px]">
                      {active.routing.decision_breakdown.map((step) => (
                        <div key={step.step} className="py-2 flex flex-wrap items-baseline justify-between gap-2">
                          <span className="font-medium text-[var(--text-primary)]">
                            {step.step}. {step.stage}
                          </span>
                          <span className="text-[var(--text-secondary)]">{step.detail}</span>
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                <div className="space-y-2 pt-2 border-t nr-divider">
                  <div className="text-[12px] font-medium uppercase tracking-wide text-[var(--text-secondary)]">
                    Evaluated Policy Rules (Click to inspect threshold)
                  </div>
                  <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
                    {(active.routing.decision_tree || []).map((node) => {
                      const isActive = selectedRule?.step === node.step;
                      return (
                        <button
                          key={node.step}
                          onClick={() => setSelectedRule(node)}
                          className="text-left p-3 rounded-md border text-[12px] transition"
                          style={{
                            backgroundColor: isActive ? 'color-mix(in srgb, var(--brand-primary) 12%, transparent)' : 'var(--bg-elevated)',
                            borderColor: isActive ? 'var(--brand-primary)' : 'var(--border-subtle)',
                          }}
                        >
                          <div className="font-medium text-[var(--brand-primary)]">
                            {node.step}. {RULE_LABELS[node.rule] || node.rule}
                          </div>
                          <div className="text-[var(--text-primary)] mt-1">{node.outcome}</div>
                        </button>
                      );
                    })}
                  </div>
                  {selectedRule && (
                    <div className="nr-elevated p-3 rounded-md text-[12px] space-y-1">
                      <div><span className="text-[var(--text-muted)]">Condition:</span> {selectedRule.condition}</div>
                      <div><span className="text-[var(--text-muted)]">Evaluated Value:</span> <span className="tabular-nums">{String(selectedRule.evaluated_value)}</span></div>
                      <div><span className="text-[var(--text-muted)]">Threshold:</span> <span className="tabular-nums">{String(selectedRule.threshold)}</span></div>
                    </div>
                  )}
                </div>
              </Card>
            )}
          </section>

          {/* 6. Verification & Escalation */}
          <section className="space-y-3">
            <h2 className="text-[14px] font-medium text-[var(--text-primary)]">6. Verification and Escalation</h2>
            <Card className="p-5 space-y-3 text-[12px]">
              <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                <div>
                  <div className="text-[var(--text-muted)]">Verification Result</div>
                  <div className="font-medium text-[var(--text-primary)] mt-0.5">
                    {active.verification?.summary || 'No verification executed'}
                  </div>
                  {active.verification?.method && (
                    <div className="text-[11px] text-[var(--text-muted)] mt-0.5">
                      Method: {active.verification.method}
                    </div>
                  )}
                </div>
                <div>
                  <div className="text-[var(--text-muted)]">Heuristic Confidence</div>
                  <div className="font-medium text-[var(--text-primary)] tabular-nums mt-0.5">
                    {active.confidence ? `${active.confidence.confidence_score}/100 (${active.confidence.verification_status})` : 'Unavailable'}
                  </div>
                  <div className="text-[11px] text-[var(--text-muted)] mt-0.5">
                    Weighted heuristic score (not calibrated probability)
                  </div>
                </div>
                <div>
                  <div className="text-[var(--text-muted)]">Escalation Status</div>
                  <div className="font-medium text-[var(--text-primary)] mt-0.5">
                    {active.escalations?.length
                      ? `${active.escalations.length} escalation triggered`
                      : 'No escalation triggered'}
                  </div>
                  {active.terminationReason && (
                    <div className="text-[11px] text-[var(--text-muted)] mt-0.5">
                      Termination: {active.terminationReason}
                    </div>
                  )}
                </div>
              </div>

              {active.escalations?.length > 0 && (
                <div className="pt-3 border-t nr-divider space-y-1.5">
                  {active.escalations.map((esc, idx) => (
                    <div key={idx} className="nr-elevated p-3 rounded-md flex flex-wrap items-center justify-between gap-2">
                      <div>
                        <span className="font-medium text-[var(--text-primary)]">{esc.action_taken}</span>
                        <div className="text-[var(--text-secondary)]">{esc.reason}</div>
                      </div>
                      <div className="tabular-nums font-medium text-[var(--status-success)]">
                        {esc.previous_confidence} → {esc.updated_confidence}
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </Card>
          </section>

          {/* 7. Resource Consumption and Outcome */}
          <section className="space-y-3">
            <h2 className="text-[14px] font-medium text-[var(--text-primary)]">7. Resource Consumption and Outcome</h2>
            <Card className="p-5 space-y-4">
              <MetricStrip
                items={[
                  { label: 'Measured Latency', value: `${active.latencyMs ?? generatorNode?.latency_ms ?? 0} ms`, unavailable: active.latencyMs === undefined && !generatorNode },
                  { label: 'Total Tokens (Measured)', value: (active.totalTokens ?? active.budget?.consumed_tokens ?? 0).toLocaleString(), unavailable: active.totalTokens === undefined && !active.budget },
                  { label: 'Prompt Tokens', value: promptTokensVal !== undefined ? promptTokensVal.toLocaleString() : 'Unavailable', unavailable: active.promptTokens === undefined },
                  { label: 'Model Calls', value: modelCallsVal ?? 'Unavailable', unavailable: modelCallsVal === undefined },
                  { label: 'Est. Cost (USD)', value: `$${active.estimatedCostUsd ?? active.budget?.consumed_cost_usd ?? 0}`, unavailable: active.estimatedCostUsd === undefined && !active.budget },
                  { label: 'Inference Mode', value: active.isLiveInference ? 'Live Groq' : 'Simulated / Budget Stop' },
                ]}
              />

              <div className="pt-3 border-t nr-divider text-[12px] space-y-1.5">
                <div className="font-medium text-[var(--text-secondary)]">
                  Baseline Benchmark Comparison (Identical Prompt)
                </div>
                {matchingBenchmarkPrompt ? (
                  <div className="nr-elevated p-3 rounded-md grid grid-cols-1 sm:grid-cols-4 gap-3 tabular-nums">
                    <div>
                      <span className="text-[var(--text-muted)]">Baseline ({matchingBenchmarkPrompt.baselineModel}):</span>{' '}
                      <span className="text-[var(--text-primary)]">
                        {matchingBenchmarkPrompt.baseline_latency_ms} ms • {matchingBenchmarkPrompt.baseline_tokens} tok
                      </span>
                    </div>
                    <div>
                      <span className="text-[var(--text-muted)]">Adaptive ({matchingBenchmarkPrompt.selected_model}):</span>{' '}
                      <span className="text-[var(--text-primary)]">
                        {matchingBenchmarkPrompt.neuroroute_latency_ms} ms • {matchingBenchmarkPrompt.neuroroute_tokens} tok
                      </span>
                    </div>
                    <div>
                      <span className="text-[var(--text-muted)]">Quality (Heuristic):</span>{' '}
                      <span className="text-[var(--text-primary)]">
                        Base {matchingBenchmarkPrompt.baseline_quality} vs Adapt {matchingBenchmarkPrompt.neuroroute_quality}
                      </span>
                    </div>
                    <div className="text-[var(--text-muted)]">
                      Run {matchingBenchmarkPrompt.benchmarkId} ({matchingBenchmarkPrompt.mode})
                    </div>
                  </div>
                ) : (
                  <div className="text-[var(--text-muted)]">
                    No recorded benchmark comparison found for this exact prompt. Run Benchmark Lab with this prompt to measure baseline vs. adaptive latency, tokens, and quality.
                  </div>
                )}
              </div>
            </Card>
          </section>
        </div>
      ) : (
        <EmptyState
          icon={Cpu}
          title="No active routing decision"
          description="Run a query in Live Execution to inspect how complexity, budget, and policy rules selected the AI model."
        />
      )}

      {/* Recent Routing Decisions */}
      <div className="space-y-2.5 pt-2 border-t nr-divider">
        <h2 className="text-[14px] font-medium text-[var(--text-primary)]">Recent Routing Decisions</h2>
        <Card className="p-4">
          <div className="divide-y divide-[var(--border-subtle)] text-[12px]">
            {decisions.slice(0, 8).map((d, i) => (
              <button
                key={i}
                type="button"
                onClick={() => loadExecution(d.execution_id)}
                disabled={!onSelectExecutionDetail}
                className="w-full py-2.5 flex flex-wrap items-center justify-between gap-2 text-left hover:bg-[var(--bg-hover)] px-2 rounded transition-colors disabled:cursor-default"
              >
                <span className="font-mono text-[var(--brand-primary)] tabular-nums">{d.execution_id}</span>
                <span className="font-mono text-[var(--text-primary)]">{d.selected_model}</span>
                <span className="text-[var(--text-muted)]">{d.strategy || 'balanced'}</span>
              </button>
            ))}
            {!decisions.length && <div className="py-4 text-[var(--text-muted)]">No routing decisions recorded yet.</div>}
          </div>
        </Card>
      </div>
    </div>
  );
}
