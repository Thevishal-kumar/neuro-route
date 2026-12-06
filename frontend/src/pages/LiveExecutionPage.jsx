import React, { useState } from 'react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import { ChevronDown, ChevronRight, Play, RotateCcw } from 'lucide-react';
import { Card, MetricStrip, PageHeader, StatusBadge } from '../components/ui';
import ExecutionGraphView from '../graph/ExecutionGraphView';

const DEMO_SCENARIOS = [
  {
    id: 'simple',
    label: '1. Simple Question',
    prompt: 'What is object-oriented programming?',
    policy: 'balanced',
    maxCost: 0.10,
    maxTokens: 6000,
    seedRag: false,
  },
  {
    id: 'complex',
    label: '2. Complex Reasoning',
    prompt: 'Design a scalable multi-tenant SaaS backend with authentication, caching, database isolation, and fault tolerance.',
    policy: 'quality_priority',
    maxCost: 0.25,
    maxTokens: 8000,
    seedRag: false,
  },
  {
    id: 'rag',
    label: '3. Document RAG',
    prompt: 'Compare the authentication mechanisms described in these uploaded documents.',
    policy: 'balanced',
    maxCost: 0.10,
    maxTokens: 6000,
    seedRag: true,
  },
  {
    id: 'tool',
    label: '4. Tool Calculation',
    prompt: 'Calculate the compound annual growth rate from 10,000 to 16,000 over four years.',
    policy: 'balanced',
    maxCost: 0.10,
    maxTokens: 6000,
    seedRag: false,
  },
  {
    id: 'budget',
    label: '5. Strict Token Budget',
    prompt: 'Design a distributed consensus engine using Raft and Paxos with multi-region replication.',
    policy: 'token_economy',
    maxCost: 0.001,
    maxTokens: 150,
    seedRag: false,
  },
];

export default function LiveExecutionPage({
  query, setQuery,
  policyPreset, setPolicyPreset,
  modality, setModality,
  maxCost, setMaxCost,
  maxTokens, setMaxTokens,
  acceptThresh, setAcceptThresh,
  forceEsc, setForceEsc,
  docs = [],
  selectedDocIds = [],
  setSelectedDocIds,
  loading, errorMsg, result, events,
  onRun, onRunDemoScenario, onInspectRouting, theme,
}) {
  const [showAdvanced, setShowAdvanced] = useState(false);

  return (
    <div className="space-y-7">
      <PageHeader
        title="Live Execution"
        subtitle="Submit a prompt or launch a Demo Mode scenario to observe real-time adaptive routing."
        actions={
          loading ? <StatusBadge status="running" />
            : result ? <StatusBadge status="completed" />
            : <StatusBadge status="waiting" />
        }
      />

      {/* Query Submission */}
      <Card className="p-4 space-y-4">
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-[12px] text-[var(--text-muted)] mr-1">Demo Mode:</span>
          {DEMO_SCENARIOS.map((sc) => (
            <button
              key={sc.id}
              disabled={loading}
              onClick={() => onRunDemoScenario(sc)}
              className="nr-btn-secondary text-[12px] px-2.5 py-1 disabled:opacity-50"
            >
              {sc.label}
            </button>
          ))}
        </div>

        <textarea
          aria-label="Query input"
          rows={3}
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          disabled={loading}
          placeholder="Enter a prompt — NeuroRoute dynamically selects the model, RAG retrieval, or deterministic tools..."
          className="nr-input w-full p-3 text-[13.5px] disabled:opacity-60"
        />

        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap items-center gap-4">
            <div className="flex items-center gap-2">
              <label htmlFor="policy-select" className="text-[12px] text-[var(--text-muted)]">
                Policy
              </label>
              <select
                id="policy-select"
                aria-label="Execution policy"
                value={policyPreset}
                onChange={(e) => setPolicyPreset(e.target.value)}
                className="nr-input px-2.5 py-1.5 text-[12px]"
              >
                <option value="balanced">Balanced Execution</option>
                <option value="speed_priority">Speed Priority</option>
                <option value="quality_priority">Quality Priority</option>
                <option value="token_economy">Token Economy</option>
              </select>
            </div>

            <button
              type="button"
              onClick={() => setShowAdvanced((s) => !s)}
              className="flex items-center gap-1 text-[12px] text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
            >
              {showAdvanced ? <ChevronDown className="w-3.5 h-3.5" /> : <ChevronRight className="w-3.5 h-3.5" />}
              Advanced Settings
            </button>
          </div>

          <div className="flex items-center gap-2">
            {result && !loading && (
              <button onClick={onRun} className="nr-btn-secondary px-3 py-1.5 text-[12px] flex items-center gap-1.5">
                <RotateCcw className="w-3.5 h-3.5" /> Rerun
              </button>
            )}
            <button
              onClick={onRun}
              disabled={loading || !query.trim()}
              className="nr-btn-primary px-4 py-1.5 text-[13px] flex items-center gap-2 disabled:opacity-50"
            >
              <Play className="w-3.5 h-3.5" />
              {loading ? 'Executing...' : 'Run Query'}
            </button>
          </div>
        </div>

        {showAdvanced && (
          <div className="pt-3 border-t nr-divider grid grid-cols-2 md:grid-cols-5 gap-3 text-[12px]">
            <div>
              <label className="text-[var(--text-muted)] block mb-1">Modality</label>
              <select value={modality} onChange={(e) => setModality(e.target.value)} className="nr-input w-full px-2.5 py-1.5">
                <option value="text">Text</option>
                <option value="image">Image (Simulated)</option>
                <option value="audio">Audio (Simulated)</option>
              </select>
            </div>
            <div>
              <label className="text-[var(--text-muted)] block mb-1">Max Cost ($)</label>
              <input type="number" step="0.001" value={maxCost} onChange={(e) => setMaxCost(e.target.value)} className="nr-input w-full px-2.5 py-1.5 tabular-nums" />
            </div>
            <div>
              <label className="text-[var(--text-muted)] block mb-1">Max Tokens</label>
              <input type="number" value={maxTokens} onChange={(e) => setMaxTokens(e.target.value)} className="nr-input w-full px-2.5 py-1.5 tabular-nums" />
            </div>
            <div>
              <label className="text-[var(--text-muted)] block mb-1">Accept Threshold</label>
              <input type="number" value={acceptThresh} onChange={(e) => setAcceptThresh(e.target.value)} className="nr-input w-full px-2.5 py-1.5 tabular-nums" />
            </div>
            <div className="flex items-end">
              <label className="flex items-center gap-2 cursor-pointer py-1.5 text-[var(--text-secondary)]">
                <input type="checkbox" checked={forceEsc} onChange={(e) => setForceEsc(e.target.checked)} />
                <span>Force Low-Confidence</span>
              </label>
            </div>
            {docs.length > 0 && setSelectedDocIds && (
              <div className="col-span-2 md:col-span-5 pt-2 border-t nr-divider">
                <div className="text-[var(--text-muted)] mb-1.5">Attach Uploaded Documents (RAG Context)</div>
                <div className="flex flex-wrap gap-2">
                  {docs.map((d) => {
                    const active = selectedDocIds.includes(d.document_id);
                    return (
                      <button
                        key={d.document_id}
                        type="button"
                        onClick={() =>
                          setSelectedDocIds((prev) =>
                            prev.includes(d.document_id)
                              ? prev.filter((id) => id !== d.document_id)
                              : [...prev, d.document_id]
                          )
                        }
                        className={`px-2.5 py-1 rounded-md text-[11.5px] border transition ${
                          active
                            ? 'bg-[var(--brand-primary)] text-white border-transparent'
                            : 'border-[var(--border-default)] text-[var(--text-secondary)] hover:bg-[var(--bg-hover)]'
                        }`}
                      >
                        {d.filename}
                      </button>
                    );
                  })}
                </div>
              </div>
            )}
          </div>
        )}

        {errorMsg && (
          <div role="alert" className="text-[12px] text-[var(--status-error)] pt-1">
            {errorMsg}
          </div>
        )}
      </Card>

      {/* Main Execution Graph */}
      <ExecutionGraphView
        nodes={result?.graph_nodes || []}
        edges={result?.graph_edges || []}
        plannedGraph={result?.planned_graph || null}
        nodeDecisions={result?.node_decisions || []}
        events={events}
        theme={theme}
      />

      {/* Output & Confidence */}
      {result && (
        <div className="space-y-6 pt-2 border-t nr-divider">
          <div className="space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex flex-wrap items-center gap-2.5 text-[12px]">
                <span className="font-medium text-[var(--text-primary)]">
                  Response ({result.is_live_inference ? 'Live Groq' : 'Simulated / Experimental'})
                </span>
                <span className="font-mono text-[var(--brand-primary)]">{result.routing_plan.selected_model}</span>
                <span className="tabular-nums text-[var(--text-muted)]">
                  {result.total_latency_ms} ms • {result.total_tokens} tokens • {result.termination_reason}
                </span>
              </div>
              <button onClick={onInspectRouting} className="text-[12px] text-[var(--brand-primary)] hover:underline">
                Inspect Routing Decision →
              </button>
            </div>
            <Card className="p-5">
              <div className="markdown-body">
                <ReactMarkdown remarkPlugins={[remarkGfm]}>{result.final_answer}</ReactMarkdown>
              </div>
            </Card>
          </div>

          <div className="space-y-2 pt-2 border-t nr-divider">
            <div className="flex flex-wrap items-center justify-between gap-2 text-[12px]">
              <span className="font-medium text-[var(--text-primary)]">Confidence & Verification</span>
              <span className="text-[var(--text-muted)]">
                Multi-signal evaluation (not a calibrated probability)
              </span>
            </div>
            <MetricStrip
              items={[
                { label: 'Combined Score', value: `${result.confidence.confidence_score}/100` },
                { label: 'Relevance', value: result.confidence.relevance_score },
                { label: 'Completeness', value: result.confidence.completeness_score },
                { label: 'Evidence', value: result.confidence.evidence_score },
                { label: 'Consistency', value: result.confidence.consistency_score },
                { label: 'Esc. Threshold', value: result.confidence.escalation_threshold ?? 75 },
              ]}
            />
            <div className="text-[12px] text-[var(--text-secondary)]">
              Verification: {result.verification_result?.summary} • Escalations: <span className="tabular-nums">{result.escalation_history?.length || 0}</span>
            </div>
            {result.confidence.low_confidence_reasons?.length > 0 && (
              <div className="text-[12px] text-[var(--status-warning)]">
                {result.confidence.low_confidence_reasons.join(' ')}
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
