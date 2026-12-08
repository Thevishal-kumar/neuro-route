import React, { useMemo, useState } from 'react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import { History, Play, Pause, SkipBack, SkipForward, Search, Trash2, Loader2 } from 'lucide-react';
import { Card, ConfirmModal, EmptyState, MetricStrip, PageHeader, StatusBadge } from '../components/ui';
import ExecutionGraphView from '../graph/ExecutionGraphView';

const PAGE_SIZE = 10;

function formatDate(iso) {
  if (!iso) return '—';
  try {
    return new Date(iso).toLocaleString();
  } catch {
    return iso;
  }
}

export default function ExecutionHistoryPage({
  executions, histLoading, histSearch, setHistSearch, histStatus, setHistStatus,
  histComplexity, setHistComplexity,
  replayExec, replayEvents, replayStep, setReplayStep, isPlaying, setIsPlaying,
  onOpenReplay, onDeleteExecution, compareIds, setCompareIds, compareData, onCompare, theme,
}) {
  const [pageIdx, setPageIdx] = useState(0);
  const [sortDesc, setSortDesc] = useState(true);
  const [confirmDeleteId, setConfirmDeleteId] = useState(null);

  const sorted = useMemo(() => {
    const arr = [...executions];
    if (!sortDesc) arr.reverse();
    return arr;
  }, [executions, sortDesc]);

  const totalPages = Math.max(1, Math.ceil(sorted.length / PAGE_SIZE));
  const safePageIdx = Math.min(pageIdx, totalPages - 1);
  const pageRows = sorted.slice(safePageIdx * PAGE_SIZE, (safePageIdx + 1) * PAGE_SIZE);
  const activeReplayEvent = replayEvents[replayStep];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Execution History"
        subtitle="Browse recorded queries, inspect routing decisions and answers, or replay past workflows."
        actions={
          <div className="flex flex-wrap gap-2 text-[12px]">
            <div className="relative">
              <Search className="w-3.5 h-3.5 absolute left-2.5 top-2.5 text-[var(--text-muted)]" />
              <input
                aria-label="Search query history"
                value={histSearch}
                onChange={(e) => { setHistSearch(e.target.value); setPageIdx(0); }}
                placeholder="Search query text..."
                className="nr-input pl-8 pr-3 py-1.5"
              />
            </div>
            <select
              aria-label="Filter by status"
              value={histStatus}
              onChange={(e) => { setHistStatus(e.target.value); setPageIdx(0); }}
              className="nr-input px-2.5 py-1.5"
            >
              <option value="">All Statuses</option>
              <option value="completed">Completed</option>
              <option value="running">Running</option>
              <option value="pending">Pending</option>
              <option value="failed">Failed</option>
            </select>
            <select
              aria-label="Filter by complexity"
              value={histComplexity}
              onChange={(e) => { setHistComplexity(e.target.value); setPageIdx(0); }}
              className="nr-input px-2.5 py-1.5"
            >
              <option value="">All Complexities</option>
              <option value="EASY">Easy</option>
              <option value="MEDIUM">Medium</option>
              <option value="COMPLEX">Complex</option>
            </select>
            <button onClick={() => setSortDesc((s) => !s)} className="nr-btn-secondary px-3 py-1.5">
              {sortDesc ? 'Newest First' : 'Oldest First'}
            </button>
          </div>
        }
      />

      {histLoading ? (
        <div className="py-10 flex items-center justify-center gap-2 text-[13px] text-[var(--text-secondary)]">
          <Loader2 className="w-4 h-4 animate-spin" />
          Loading execution history...
        </div>
      ) : pageRows.length ? (
        <Card className="overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-[12px]">
              <thead className="bg-[var(--bg-elevated)] text-[var(--text-secondary)] text-[11px] uppercase">
                <tr>
                  <th className="px-4 py-2.5 font-medium">Query</th>
                  <th className="px-4 py-2.5 font-medium">Date</th>
                  <th className="px-4 py-2.5 font-medium">Status</th>
                  <th className="px-4 py-2.5 font-medium">Complexity</th>
                  <th className="px-4 py-2.5 font-medium">Model</th>
                  <th className="px-4 py-2.5 font-medium text-right">Duration</th>
                  <th className="px-4 py-2.5 font-medium text-right">Tokens</th>
                  <th className="px-4 py-2.5 font-medium text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--border-subtle)]">
                {pageRows.map((ex) => (
                  <tr
                    key={ex.execution_id}
                    onClick={() => onOpenReplay(ex.execution_id)}
                    className="hover:bg-[var(--bg-hover)] cursor-pointer transition-colors"
                  >
                    <td className="px-4 py-2.5 truncate max-w-xs font-medium text-[var(--text-primary)]">{ex.query}</td>
                    <td className="px-4 py-2.5 text-[var(--text-muted)] whitespace-nowrap">{formatDate(ex.created_at)}</td>
                    <td className="px-4 py-2.5"><StatusBadge status={ex.status} /></td>
                    <td className="px-4 py-2.5 text-[var(--text-secondary)] capitalize">{(ex.complexity_level || 'pending').toLowerCase()}</td>
                    <td className="px-4 py-2.5 font-mono text-[var(--text-secondary)]">{ex.selected_model || '—'}</td>
                    <td className="px-4 py-2.5 text-right tabular-nums text-[var(--text-secondary)]">{ex.total_latency_ms} ms</td>
                    <td className="px-4 py-2.5 text-right tabular-nums text-[var(--text-secondary)]">{ex.total_tokens ?? 0}</td>
                    <td className="px-4 py-2.5 text-right whitespace-nowrap" onClick={(e) => e.stopPropagation()}>
                      <div className="inline-flex items-center gap-1.5">
                        <button onClick={() => onOpenReplay(ex.execution_id)} className="nr-btn-secondary px-2.5 py-1 text-[11px]">
                          Inspect
                        </button>
                        <button
                          aria-label={`Delete execution ${ex.execution_id}`}
                          title="Delete record"
                          onClick={() => setConfirmDeleteId(ex.execution_id)}
                          className="p-1.5 rounded text-[var(--status-error)] hover:bg-[var(--bg-elevated)]"
                        >
                          <Trash2 className="w-3.5 h-3.5" />
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="px-4 py-2.5 border-t border-[var(--border-subtle)] flex items-center justify-between text-[12px] text-[var(--text-muted)] tabular-nums">
            <span>Page {safePageIdx + 1} of {totalPages} ({sorted.length} total)</span>
            <div className="flex gap-2">
              <button disabled={safePageIdx === 0} onClick={() => setPageIdx(Math.max(0, safePageIdx - 1))} className="nr-btn-secondary px-2.5 py-1 disabled:opacity-40">Prev</button>
              <button disabled={safePageIdx + 1 >= totalPages} onClick={() => setPageIdx(Math.min(totalPages - 1, safePageIdx + 1))} className="nr-btn-secondary px-2.5 py-1 disabled:opacity-40">Next</button>
            </div>
          </div>
        </Card>
      ) : (
        <EmptyState icon={History} title="No matching executions" description="Clear your search filters or submit a query in Live Execution." />
      )}

      {replayExec && (
        <div className="space-y-5 pt-4 border-t nr-divider">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex flex-wrap items-center gap-2.5">
              <StatusBadge status="warning" labelOverride="Historical Replay" />
              <span className="text-[13px] font-semibold font-mono text-[var(--text-primary)]">{replayExec.execution.execution_id}</span>
              <span className="text-[12px] text-[var(--text-muted)] tabular-nums">
                Step {replayStep + 1} of {Math.max(1, replayEvents.length)}
              </span>
            </div>
            <div className="flex items-center gap-2">
              <button aria-label="Previous step" title="Previous step" onClick={() => setReplayStep((s) => Math.max(0, s - 1))} className="nr-btn-secondary p-2"><SkipBack className="w-4 h-4" /></button>
              <button aria-label={isPlaying ? 'Pause replay' : 'Play replay'} title={isPlaying ? 'Pause' : 'Play'} onClick={() => setIsPlaying((p) => !p)} className="nr-btn-primary p-2">
                {isPlaying ? <Pause className="w-4 h-4" /> : <Play className="w-4 h-4" />}
              </button>
              <button aria-label="Next step" title="Next step" onClick={() => setReplayStep((s) => Math.min(replayEvents.length - 1, s + 1))} className="nr-btn-secondary p-2"><SkipForward className="w-4 h-4" /></button>
            </div>
          </div>

          <Card className="p-4 space-y-3">
            <div className="text-[12px] text-[var(--text-muted)]">Original Query</div>
            <div className="text-[13.5px] font-medium text-[var(--text-primary)]">{replayExec.execution.query}</div>

            {replayExec.execution.error_message && (
              <div className="text-[12px] text-[var(--status-error)]">
                Failure Reason: {replayExec.execution.error_message}
              </div>
            )}

            {replayExec.execution.final_answer && (
              <div className="pt-2 border-t nr-divider">
                <div className="text-[12px] text-[var(--text-muted)] mb-1.5">Final Response</div>
                <div className="markdown-body">
                  <ReactMarkdown remarkPlugins={[remarkGfm]}>{replayExec.execution.final_answer}</ReactMarkdown>
                </div>
              </div>
            )}
          </Card>

          <MetricStrip
            items={[
              { label: 'Model', value: replayExec.execution.selected_model || '—' },
              { label: 'Latency', value: `${replayExec.execution.total_latency_ms} ms` },
              { label: 'Total Tokens', value: replayExec.execution.total_tokens ?? 0 },
              { label: 'Est. Cost', value: `$${replayExec.execution.estimated_cost_usd ?? 0}` },
              { label: 'Confidence', value: replayExec.confidence?.confidence_score ? `${replayExec.confidence.confidence_score}/100` : 'Not evaluated' },
              { label: 'Outcome', value: replayExec.execution.termination_reason || replayExec.execution.status },
            ]}
          />

          {replayExec.routing?.explanation && (
            <div className="text-[12px] text-[var(--text-secondary)]">
              <strong className="text-[var(--text-primary)]">Routing Decision:</strong> {replayExec.routing.explanation}
            </div>
          )}

          {activeReplayEvent && (
            <div className="text-[12px] font-mono nr-elevated p-3 rounded-md tabular-nums">
              [{formatDate(activeReplayEvent.actual_start_time)}] <strong>{activeReplayEvent.component_name}</strong>: {activeReplayEvent.output_summary} ({activeReplayEvent.duration_ms}ms)
            </div>
          )}

          <ExecutionGraphView
            nodes={replayExec.nodes}
            edges={replayExec.edges}
            plannedGraph={replayExec.planned_graph}
            nodeDecisions={replayExec.node_decisions || []}
            events={replayEvents.slice(0, replayStep + 1)}
            isReplay={true}
            activeNodeId={activeReplayEvent?.destination_node}
            theme={theme}
          />
        </div>
      )}

      <div className="space-y-3 pt-4 border-t nr-divider">
        <h2 className="text-[14px] font-medium text-[var(--text-primary)]">Compare Two Executions</h2>
        <div className="flex flex-wrap gap-2 text-[12px]">
          <select aria-label="Execution A" value={compareIds.a} onChange={(e) => setCompareIds({ ...compareIds, a: e.target.value })} className="nr-input px-2.5 py-1.5">
            <option value="">Select Execution A...</option>
            {executions.map((ex) => <option key={ex.execution_id} value={ex.execution_id}>{ex.execution_id} — {ex.query.slice(0, 30)}</option>)}
          </select>
          <select aria-label="Execution B" value={compareIds.b} onChange={(e) => setCompareIds({ ...compareIds, b: e.target.value })} className="nr-input px-2.5 py-1.5">
            <option value="">Select Execution B...</option>
            {executions.map((ex) => <option key={ex.execution_id} value={ex.execution_id}>{ex.execution_id} — {ex.query.slice(0, 30)}</option>)}
          </select>
          <button onClick={onCompare} disabled={!compareIds.a || !compareIds.b} className="nr-btn-primary px-3.5 py-1.5 disabled:opacity-40">
            Compare
          </button>
        </div>
        {compareData.a && compareData.b && (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-[12px]">
            {[compareData.a.execution, compareData.b.execution].map((ex, i) => (
              <Card key={i} className="p-4 space-y-1.5 tabular-nums">
                <div className="font-mono text-[var(--brand-primary)]">{ex.execution_id}</div>
                <div className="font-medium text-[var(--text-primary)] truncate">{ex.query}</div>
                <div><span className="text-[var(--text-muted)]">Model:</span> <span className="font-mono">{ex.selected_model}</span></div>
                <div><span className="text-[var(--text-muted)]">Complexity:</span> {ex.complexity_level} ({ex.complexity_score})</div>
                <div><span className="text-[var(--text-muted)]">Latency:</span> {ex.total_latency_ms} ms</div>
                <div><span className="text-[var(--text-muted)]">Tokens:</span> {ex.total_tokens}</div>
                <div><span className="text-[var(--text-muted)]">Confidence:</span> {ex.confidence_score}%</div>
              </Card>
            ))}
          </div>
        )}
      </div>

      <ConfirmModal
        open={Boolean(confirmDeleteId)}
        title="Delete Execution Record?"
        message="This will permanently remove this query and its recorded workflow from execution history."
        confirmLabel="Delete Record"
        onCancel={() => setConfirmDeleteId(null)}
        onConfirm={() => {
          onDeleteExecution(confirmDeleteId);
          setConfirmDeleteId(null);
        }}
      />
    </div>
  );
}
