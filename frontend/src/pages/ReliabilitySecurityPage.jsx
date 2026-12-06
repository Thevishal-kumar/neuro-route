import React, { useMemo, useState } from 'react';
import { ShieldCheck } from 'lucide-react';
import { Card, EmptyState, PageHeader, StatusBadge } from '../components/ui';

const EVENT_LABELS = {
  groq_retry_recovered: 'AI Model Retry Succeeded',
  groq_api_failure: 'AI Model Request Failed',
  rag_retrieval_failure: 'Knowledge Retrieval Failed',
  tool_execution_failure: 'Tool Execution Failed',
  secret_redaction: 'Sensitive Data Redacted',
  prompt_injection_detected: 'Prompt Safety Flag',
};

const ACTION_LABELS = {
  exponential_backoff_retry: 'Automatic retry with backoff',
  bounded_retry_exhausted: 'Stopped after retry limit',
  redacted_in_logs: 'Redacted from execution logs',
  flagged_in_audit_log: 'Flagged for review',
  degraded_without_context: 'Proceeded without document context',
  reported_tool_error: 'Reported tool error safely',
};

function formatComponentName(raw = '') {
  if (raw.startsWith('groq:')) return `AI Model (${raw.slice(5)})`;
  if (raw === 'security_guard') return 'Security Guard';
  if (raw === 'rag_engine') return 'Knowledge Retrieval';
  if (raw === 'tool_executor') return 'Tool Execution';
  return raw || 'System Component';
}

export default function ReliabilitySecurityPage({ events, relSeverity, setRelSeverity }) {
  const [compFilter, setCompFilter] = useState('');
  const [typeFilter, setTypeFilter] = useState('');

  const filtered = useMemo(() => {
    return events.filter((ev) => {
      const friendlyComp = formatComponentName(ev.component).toLowerCase();
      const mComp = !compFilter || friendlyComp.includes(compFilter.toLowerCase());
      const mType = !typeFilter || ev.event_type === typeFilter;
      return mComp && mType;
    });
  }, [events, compFilter, typeFilter]);

  return (
    <div className="space-y-6">
      <PageHeader
        title="Reliability & Security"
        subtitle="Monitor automatic retries, service failures, sensitive data redaction, and prompt safety events."
        actions={
          <div className="flex flex-wrap gap-2 text-[12px]">
            <input
              aria-label="Filter by component"
              value={compFilter}
              onChange={(e) => setCompFilter(e.target.value)}
              placeholder="Component..."
              className="nr-input px-2.5 py-1.5"
            />
            <select aria-label="Filter by event type" value={typeFilter} onChange={(e) => setTypeFilter(e.target.value)} className="nr-input px-2.5 py-1.5">
              <option value="">All Event Types</option>
              <option value="groq_retry_recovered">AI Model Retry Succeeded</option>
              <option value="groq_api_failure">AI Model Request Failed</option>
              <option value="rag_retrieval_failure">Knowledge Retrieval Failed</option>
              <option value="tool_execution_failure">Tool Execution Failed</option>
              <option value="secret_redaction">Sensitive Data Redacted</option>
              <option value="prompt_injection_detected">Prompt Safety Flag</option>
            </select>
            <select aria-label="Filter by severity" value={relSeverity} onChange={(e) => setRelSeverity(e.target.value)} className="nr-input px-2.5 py-1.5">
              <option value="">All Severities</option>
              <option value="info">Info</option>
              <option value="warning">Warning</option>
              <option value="error">Error</option>
            </select>
          </div>
        }
      />

      {filtered.length ? (
        <Card className="overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-[12px]">
              <thead className="bg-[var(--bg-elevated)] text-[var(--text-secondary)] text-[11px] uppercase">
                <tr>
                  <th className="px-4 py-2.5 font-medium">Severity</th>
                  <th className="px-4 py-2.5 font-medium">Event</th>
                  <th className="px-4 py-2.5 font-medium">Component</th>
                  <th className="px-4 py-2.5 font-medium text-right">Retries</th>
                  <th className="px-4 py-2.5 font-medium">Recovery Action</th>
                  <th className="px-4 py-2.5 font-medium">Outcome</th>
                  <th className="px-4 py-2.5 font-medium">Summary</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--border-subtle)]">
                {filtered.map((ev, i) => (
                  <tr key={i}>
                    <td className="px-4 py-2.5"><StatusBadge status={ev.severity} /></td>
                    <td className="px-4 py-2.5 font-medium text-[var(--text-primary)]">{EVENT_LABELS[ev.event_type] || ev.event_type}</td>
                    <td className="px-4 py-2.5 text-[var(--text-secondary)]">{formatComponentName(ev.component)}</td>
                    <td className="px-4 py-2.5 text-right tabular-nums">{ev.retry_count ?? 0}</td>
                    <td className="px-4 py-2.5 text-[var(--text-secondary)]">{ACTION_LABELS[ev.recovery_action] || ev.recovery_action}</td>
                    <td className="px-4 py-2.5">
                      <StatusBadge
                        status={ev.recovery_result === 'success' ? 'completed' : ev.recovery_result === 'failed' ? 'failed' : 'warning'}
                        labelOverride={ev.recovery_result}
                      />
                    </td>
                    <td className="px-4 py-2.5 truncate max-w-xs text-[var(--text-muted)]">{ev.error_message}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      ) : (
        <EmptyState
          icon={ShieldCheck}
          title="No reliability or security events recorded"
          description="Retries, service failures, data redactions, and safety flags will appear here when triggered."
        />
      )}
    </div>
  );
}
