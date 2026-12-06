import React from 'react';
import { BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer, CartesianGrid, LineChart, Line } from 'recharts';
import { Activity } from 'lucide-react';
import { Card, EmptyState, MetricStrip, PageHeader, StatusBadge } from '../components/ui';

export default function OverviewPage({ overview, performance, executions, modelStats, health, onSelectExecution, theme }) {
  const total = overview?.total_requests ?? 0;
  const failedCount = executions.filter((e) => e.status === 'failed').length;
  const successCount = Math.max(0, total - failedCount);

  const gridStroke = theme === 'light' ? '#E8ECF2' : '#222733';
  const tickFill = theme === 'light' ? '#6C7585' : '#737D8D';
  const tooltipStyle = {
    backgroundColor: theme === 'light' ? '#FFFFFF' : '#202633',
    borderColor: theme === 'light' ? '#DCE1EA' : '#2A303C',
    color: theme === 'light' ? '#16191F' : '#E5E9F0',
    fontSize: 12,
    borderRadius: 6,
  };

  return (
    <div className="space-y-8">
      <PageHeader
        title="NeuroRoute Overview"
        subtitle="Adaptive inference telemetry, model utilization, and execution history."
      />

      <MetricStrip
        items={[
          { label: 'Total Executions', value: total.toLocaleString() },
          { label: 'Successful', value: successCount.toLocaleString() },
          { label: 'Avg Latency', value: `${overview?.avg_latency_ms ?? 0} ms`, unavailable: total === 0 },
          { label: 'Actual Tokens', value: (overview?.total_tokens ?? 0).toLocaleString() },
          { label: 'Failed', value: failedCount.toLocaleString() },
          { label: 'Model Calls', value: (overview?.total_model_calls ?? 0).toLocaleString() },
        ]}
      />

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6 pt-2 border-t nr-divider">
        <div className="lg:col-span-2 space-y-3">
          <h2 className="text-[14px] font-medium text-[var(--text-primary)]">Execution Latency Trend (ms)</h2>
          {performance.length ? (
            <Card className="p-4 h-56">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={performance}>
                  <CartesianGrid vertical={false} stroke={gridStroke} />
                  <XAxis dataKey="id" hide />
                  <YAxis stroke={tickFill} fontSize={11} axisLine={false} tickLine={false} />
                  <Tooltip contentStyle={tooltipStyle} />
                  <Line
                    type="monotone"
                    dataKey="latency_ms"
                    stroke="#6B91E8"
                    strokeWidth={1.75}
                    dot={false}
                    name="Latency (ms)"
                  />
                </LineChart>
              </ResponsiveContainer>
            </Card>
          ) : (
            <EmptyState
              icon={Activity}
              title="No activity recorded yet"
              description="Run a query in Live Execution to populate execution latency trends."
            />
          )}
        </div>

        <div className="space-y-4">
          <h2 className="text-[14px] font-medium text-[var(--text-primary)]">Infrastructure & Models</h2>
          <div className="space-y-2 text-[13px] pb-3 border-b nr-divider">
            <div className="flex items-center justify-between py-1">
              <span className="text-[var(--text-secondary)]">Execution Records</span>
              <StatusBadge
                status={health?.database?.mongodb === 'connected' ? 'completed' : 'warning'}
                labelOverride={health?.database?.mongodb === 'connected' ? 'Connected' : 'Local Fallback'}
              />
            </div>
            <div className="flex items-center justify-between py-1">
              <span className="text-[var(--text-secondary)]">AI Model Provider</span>
              <StatusBadge
                status={health?.providers?.groq === 'live' ? 'completed' : 'warning'}
                labelOverride={health?.providers?.groq === 'live' ? 'Live' : 'Demo Mode'}
              />
            </div>
          </div>

          <div>
            <div className="text-[12px] text-[var(--text-muted)] mb-2">Model Call Distribution</div>
            {modelStats.length ? (
              <div className="h-32">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={modelStats}>
                    <XAxis dataKey="model" stroke={tickFill} fontSize={10} axisLine={false} tickLine={false} />
                    <YAxis stroke={tickFill} fontSize={10} axisLine={false} tickLine={false} />
                    <Tooltip contentStyle={tooltipStyle} />
                    <Bar dataKey="calls" fill="#6B91E8" radius={[3, 3, 0, 0]} name="Calls" />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            ) : (
              <div className="text-[12px] text-[var(--text-muted)]">No model calls recorded yet.</div>
            )}
          </div>
        </div>
      </div>

      <div className="space-y-3 pt-2 border-t nr-divider">
        <div className="flex items-center justify-between">
          <h2 className="text-[14px] font-medium text-[var(--text-primary)]">Recent Executions</h2>
          <span className="text-[12px] text-[var(--text-muted)]">Select a row to replay</span>
        </div>
        <Card className="overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-[13px]">
              <thead className="bg-[var(--bg-elevated)] text-[var(--text-secondary)] text-[11px] uppercase">
                <tr>
                  <th className="px-4 py-2.5 font-medium">Execution ID</th>
                  <th className="px-4 py-2.5 font-medium">Prompt</th>
                  <th className="px-4 py-2.5 font-medium">Model</th>
                  <th className="px-4 py-2.5 font-medium">Status</th>
                  <th className="px-4 py-2.5 font-medium text-right">Latency</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--border-subtle)]">
                {executions.slice(0, 6).map((ex) => (
                  <tr
                    key={ex.execution_id}
                    onClick={() => onSelectExecution(ex.execution_id)}
                    className="hover:bg-[var(--bg-hover)] cursor-pointer transition-colors"
                  >
                    <td className="px-4 py-2.5 font-mono text-[12px] tabular-nums text-[var(--brand-primary)]">
                      {ex.execution_id}
                    </td>
                    <td className="px-4 py-2.5 truncate max-w-xs text-[var(--text-primary)]">{ex.query}</td>
                    <td className="px-4 py-2.5 font-mono text-[12px] text-[var(--text-secondary)]">{ex.selected_model}</td>
                    <td className="px-4 py-2.5"><StatusBadge status={ex.status} /></td>
                    <td className="px-4 py-2.5 text-right tabular-nums text-[var(--text-secondary)]">{ex.total_latency_ms} ms</td>
                  </tr>
                ))}
                {!executions.length && (
                  <tr>
                    <td colSpan={5} className="p-6 text-center text-[12px] text-[var(--text-muted)]">
                      No executions persisted yet.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </Card>
      </div>
    </div>
  );
}
