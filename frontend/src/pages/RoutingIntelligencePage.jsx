import React, { useState } from 'react';
import { Cpu, ChevronDown, ChevronRight } from 'lucide-react';
import { Card, EmptyState, PageHeader, StatusBadge } from '../components/ui';

const ROLE_LABELS = {
  FAST_MODEL: 'Fast Model',
  ADVANCED_MODEL: 'Advanced Model',
  VERIFICATION_MODEL: 'Verification Model',
};

const RULE_LABELS = {
  complexity_and_policy_check: 'Task Complexity & Policy',
  budget_sufficiency_check: 'Budget Sufficiency',
  rag_and_tool_activation: 'Retrieval & Tool Needs',
  verification_policy_check: 'Verification Requirement',
};

export default function RoutingIntelligencePage({ result, decisions }) {
  const [selectedRule, setSelectedRule] = useState(null);
  const [showPolicyDetails, setShowPolicyDetails] = useState(false);

  return (
    <div className="space-y-6">
      <PageHeader
        title="Routing Intelligence"
        subtitle="Understand why NeuroRoute selected a model and why alternatives were rejected or deferred."
      />

      {result ? (
        <div className="space-y-6">
          <Card className="p-5 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <div className="text-[11px] uppercase tracking-wide text-[var(--text-muted)]">Selected Model</div>
                <div className="text-[18px] font-semibold font-mono text-[var(--brand-primary)] mt-0.5">
                  {result.routing_plan.selected_model}
                </div>
              </div>
              <div className="text-right">
                <div className="text-[11px] uppercase tracking-wide text-[var(--text-muted)]">Detected Complexity</div>
                <div className="text-[14px] font-medium tabular-nums mt-0.5">
                  {result.complexity.complexity_level} ({result.complexity.complexity_score}/100)
                </div>
              </div>
            </div>
            <p className="text-[13px] text-[var(--text-secondary)]">{result.routing_plan.explanation}</p>
            <ul className="text-[12px] space-y-1 text-[var(--text-primary)] pt-1">
              {(result.routing_plan.reasons || []).map((r, i) => (
                <li key={i}>• {r}</li>
              ))}
            </ul>

            <button
              onClick={() => setShowPolicyDetails((s) => !s)}
              className="flex items-center gap-1 text-[12px] text-[var(--text-secondary)] hover:text-[var(--text-primary)] pt-2"
            >
              {showPolicyDetails ? <ChevronDown className="w-3.5 h-3.5" /> : <ChevronRight className="w-3.5 h-3.5" />}
              Budget & Policy Parameters
            </button>
            {showPolicyDetails && result.routing_plan.policy_factors && (
              <div className="nr-elevated p-3 rounded-md grid grid-cols-2 sm:grid-cols-3 gap-3 text-[12px] tabular-nums">
                <div><span className="text-[var(--text-muted)]">Policy:</span> {result.routing_plan.policy_factors.policy_preset || 'balanced'}</div>
                <div><span className="text-[var(--text-muted)]">Role:</span> {ROLE_LABELS[result.routing_plan.policy_factors.selected_role] || result.routing_plan.policy_factors.selected_role}</div>
                <div><span className="text-[var(--text-muted)]">Token Limit:</span> {result.routing_plan.policy_factors.budget_max_tokens}</div>
                <div><span className="text-[var(--text-muted)]">Time Limit:</span> {result.routing_plan.policy_factors.budget_max_time_ms} ms</div>
                <div><span className="text-[var(--text-muted)]">Cost Limit:</span> ${result.routing_plan.policy_factors.budget_max_cost_usd}</div>
              </div>
            )}
          </Card>

          {/* Models Considered */}
          <div className="space-y-2.5">
            <h2 className="text-[14px] font-medium text-[var(--text-primary)]">Models Considered</h2>
            <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
              {(result.routing_plan.models_considered || []).map((m, i) => (
                <Card key={i} className="p-4 space-y-2">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-mono text-[12px] font-semibold truncate text-[var(--text-primary)]">{m.model}</span>
                    <StatusBadge
                      status={m.status === 'SELECTED' ? 'completed' : m.status === 'DEFERRED' ? 'warning' : 'skipped'}
                      labelOverride={m.status === 'SELECTED' ? 'Selected' : m.status === 'DEFERRED' ? 'Deferred' : 'Rejected'}
                    />
                  </div>
                  <div className="text-[11px] text-[var(--text-muted)]">{ROLE_LABELS[m.role] || m.role}</div>
                  <p className="text-[12px] text-[var(--text-secondary)] leading-relaxed">{m.reason}</p>
                </Card>
              ))}
            </div>
          </div>

          {/* Decision Conditions */}
          <Card className="p-5 space-y-3">
            <div className="text-[12px] font-medium uppercase tracking-wide text-[var(--text-secondary)]">
              Routing Conditions (Click to inspect)
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
              {(result.routing_plan.decision_tree || []).map((node) => {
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
          </Card>
        </div>
      ) : (
        <EmptyState
          icon={Cpu}
          title="No active routing decision"
          description="Run a query in Live Execution to inspect how complexity, budget, and policy rules selected the AI model."
        />
      )}

      <div className="space-y-2.5 pt-2 border-t nr-divider">
        <h2 className="text-[14px] font-medium text-[var(--text-primary)]">Recent Routing Decisions</h2>
        <Card className="p-4">
          <div className="divide-y divide-[var(--border-subtle)] text-[12px]">
            {decisions.slice(0, 8).map((d, i) => (
              <div key={i} className="py-2.5 flex flex-wrap items-center justify-between gap-2">
                <span className="font-mono text-[var(--brand-primary)] tabular-nums">{d.execution_id}</span>
                <span className="font-mono text-[var(--text-primary)]">{d.selected_model}</span>
                <span className="text-[var(--text-muted)]">{d.strategy || 'balanced'}</span>
              </div>
            ))}
            {!decisions.length && <div className="py-4 text-[var(--text-muted)]">No routing decisions recorded yet.</div>}
          </div>
        </Card>
      </div>
    </div>
  );
}
