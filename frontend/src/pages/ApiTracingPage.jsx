import React, { useMemo, useState } from 'react';
import { Network, Search, X, ChevronDown, ChevronRight } from 'lucide-react';
import { CallTypeBadge, Card, EmptyState, PageHeader, StatusBadge } from '../components/ui';

export default function ApiTracingPage({ events = [], executions = [], onLoadExecutionEvents }) {
  const [search, setSearch] = useState('');
  const [callFilter, setCallFilter] = useState('all');
  const [statusFilter, setStatusFilter] = useState('all');
  const [selectedEvent, setSelectedEvent] = useState(null);
  const [showAdvanced, setShowAdvanced] = useState(false);

  const filtered = useMemo(() => {
    return events.filter((ev) => {
      const matchSearch =
        !search ||
        (ev.component_name || '').toLowerCase().includes(search.toLowerCase()) ||
        (ev.output_summary || '').toLowerCase().includes(search.toLowerCase());
      const matchType = callFilter === 'all' || ev.call_type === callFilter;
      const matchStatus = statusFilter === 'all' || ev.status === statusFilter;
      return matchSearch && matchType && matchStatus;
    });
  }, [events, search, callFilter, statusFilter]);

  return (
    <div className="space-y-6">
      <PageHeader
        title="Service Activity"
        subtitle="Chronological log of API requests, AI model calls, orchestration steps, and record storage."
        actions={
          <select
            aria-label="Select execution to inspect"
            onChange={(e) => e.target.value && onLoadExecutionEvents(e.target.value)}
            className="nr-input px-3 py-1.5 text-[12px]"
          >
            <option value="">Load Execution Activity...</option>
            {executions.map((ex) => (
              <option key={ex.execution_id} value={ex.execution_id}>
                {ex.execution_id} — {ex.query.slice(0, 35)}
              </option>
            ))}
          </select>
        }
      />

      <Card className="p-3 flex flex-wrap items-center gap-3 text-[12px]">
        <div className="relative flex-1 min-w-[200px]">
          <Search className="w-3.5 h-3.5 absolute left-3 top-2.5 text-[var(--text-muted)]" />
          <input
            aria-label="Search activity"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Filter by component or action..."
            className="nr-input w-full pl-8 pr-3 py-1.5"
          />
        </div>
        <select aria-label="Filter by interaction type" value={callFilter} onChange={(e) => setCallFilter(e.target.value)} className="nr-input px-2.5 py-1.5">
          <option value="all">All Categories</option>
          <option value="http_api">API Request</option>
          <option value="external_groq">AI Model Call</option>
          <option value="internal_python">Orchestration</option>
          <option value="mongodb">Record Storage</option>
        </select>
        <select aria-label="Filter by status" value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)} className="nr-input px-2.5 py-1.5">
          <option value="all">All Statuses</option>
          <option value="completed">Completed</option>
          <option value="failed">Failed</option>
        </select>
      </Card>

      {filtered.length ? (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
          <Card className="lg:col-span-2 overflow-hidden">
            <div className="divide-y divide-[var(--border-subtle)]">
              {filtered.map((ev) => {
                const isSelected = selectedEvent?.event_id === ev.event_id;
                return (
                  <button
                    key={ev.event_id}
                    onClick={() => { setSelectedEvent(ev); setShowAdvanced(false); }}
                    className="w-full text-left p-4 transition-colors flex items-center justify-between gap-3"
                    style={{ backgroundColor: isSelected ? 'var(--bg-hover)' : 'transparent' }}
                  >
                    <div className="space-y-1 min-w-0">
                      <div className="flex items-center gap-2">
                        <CallTypeBadge callType={ev.call_type} />
                        <span className="text-[13px] font-medium truncate text-[var(--text-primary)]">{ev.component_name}</span>
                      </div>
                      <div className="text-[12px] text-[var(--text-muted)] truncate">
                        {ev.output_summary || ev.event_type}
                      </div>
                    </div>
                    <div className="flex items-center gap-3 shrink-0">
                      <StatusBadge status={ev.status} />
                      <span className="text-[12px] font-mono tabular-nums text-[var(--text-secondary)]">{ev.duration_ms} ms</span>
                    </div>
                  </button>
                );
              })}
            </div>
          </Card>

          <Card className="p-4 space-y-4">
            {selectedEvent ? (
              <div className="space-y-3 text-[12px]">
                <div className="flex items-center justify-between">
                  <span className="font-semibold text-[14px]">{selectedEvent.component_name}</span>
                  <button aria-label="Close activity detail" onClick={() => setSelectedEvent(null)} className="text-[var(--text-muted)] hover:text-[var(--text-primary)]">
                    <X className="w-4 h-4" />
                  </button>
                </div>
                <div className="flex items-center gap-2">
                  <CallTypeBadge callType={selectedEvent.call_type} />
                  <StatusBadge status={selectedEvent.status} />
                </div>
                <div className="space-y-1.5 text-[var(--text-secondary)]">
                  <div><span className="text-[var(--text-muted)]">From:</span> {selectedEvent.source_node}</div>
                  <div><span className="text-[var(--text-muted)]">To:</span> {selectedEvent.destination_node}</div>
                  <div><span className="text-[var(--text-muted)]">Duration:</span> <span className="tabular-nums">{selectedEvent.duration_ms} ms</span></div>
                  {selectedEvent.model_id && (
                    <div><span className="text-[var(--text-muted)]">Model:</span> <span className="font-mono">{selectedEvent.model_id}</span></div>
                  )}
                </div>
                <div>
                  <div className="text-[var(--text-muted)] mb-1">Input Summary</div>
                  <div className="nr-elevated p-2.5 rounded-md">{selectedEvent.input_summary || '—'}</div>
                </div>
                <div>
                  <div className="text-[var(--text-muted)] mb-1">Action Result</div>
                  <div className="nr-elevated p-2.5 rounded-md">{selectedEvent.output_summary || '—'}</div>
                </div>
                <button onClick={() => setShowAdvanced((s) => !s)} className="flex items-center gap-1 text-[var(--text-secondary)] hover:text-[var(--text-primary)]">
                  {showAdvanced ? <ChevronDown className="w-3.5 h-3.5" /> : <ChevronRight className="w-3.5 h-3.5" />}
                  Advanced View
                </button>
                {showAdvanced && (
                  <div className="nr-elevated p-2.5 rounded-md space-y-1 text-[11px] tabular-nums">
                    <div><span className="text-[var(--text-muted)]">Execution ID:</span> <span className="font-mono">{selectedEvent.execution_id}</span></div>
                    <div><span className="text-[var(--text-muted)]">Timestamp:</span> {selectedEvent.actual_start_time}</div>
                    {selectedEvent.token_usage && (
                      <div><span className="text-[var(--text-muted)]">Tokens:</span> {selectedEvent.token_usage.total_tokens}</div>
                    )}
                    {selectedEvent.error && (
                      <div className="text-[var(--status-error)]">Error: {selectedEvent.error}</div>
                    )}
                  </div>
                )}
              </div>
            ) : (
              <div className="text-[12px] text-[var(--text-muted)] py-8 text-center">
                Select any activity entry to inspect its input, outcome, and duration.
              </div>
            )}
          </Card>
        </div>
      ) : (
        <EmptyState
          icon={Network}
          title="No activity entries match"
          description="Submit a query in Live Execution or select a past execution above to inspect its activity log."
        />
      )}
    </div>
  );
}
