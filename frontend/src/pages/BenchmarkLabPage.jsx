import React, { useState } from 'react';
import { BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer, CartesianGrid, Legend } from 'recharts';
import { FlaskConical, Play } from 'lucide-react';
import { Card, EmptyState, MetricStrip, PageHeader, StatusBadge } from '../components/ui';

export default function BenchmarkLabPage({ benchmarks, benchLoading, onRunBenchmark, theme }) {
  const [customPrompts, setCustomPrompts] = useState('');
  const [repeats, setRepeats] = useState(1);
  const [policyPreset, setPolicyPreset] = useState('balanced');
  const latest = benchmarks[0]?.summary_json;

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
    <div className="space-y-7">
      <PageHeader
        title="Benchmark Lab"
        subtitle="Compare fixed-model Baseline against NeuroRoute Adaptive execution using identical prompts."
        actions={
          <button
            onClick={() => onRunBenchmark({ customPrompts, repeats, policyPreset })}
            disabled={benchLoading}
            className="nr-btn-primary px-4 py-1.5 text-[13px] flex items-center gap-2 disabled:opacity-50"
          >
            <Play className="w-3.5 h-3.5" />
            {benchLoading ? 'Running...' : 'Run Benchmark'}
          </button>
        }
      />

      <div className="grid grid-cols-1 md:grid-cols-6 gap-4 text-[12px]">
        <div className="md:col-span-4">
          <label className="text-[var(--text-secondary)] block mb-1.5">
            Custom Test Prompts (optional, one per line; defaults to 8-prompt suite)
          </label>
          <textarea
            rows={2}
            value={customPrompts}
            onChange={(e) => setCustomPrompts(e.target.value)}
            placeholder="e.g. What is TCP?\nCalculate 125 * 48."
            className="nr-input w-full p-2.5"
          />
        </div>
        <div>
          <label className="text-[var(--text-secondary)] block mb-1.5">Adaptive Policy</label>
          <select
            value={policyPreset}
            onChange={(e) => setPolicyPreset(e.target.value)}
            className="nr-input w-full px-3 py-2"
          >
            <option value="balanced">Balanced Execution</option>
            <option value="speed_priority">Speed Priority</option>
            <option value="quality_priority">Quality Priority</option>
            <option value="token_economy">Token Economy</option>
          </select>
        </div>
        <div>
          <label className="text-[var(--text-secondary)] block mb-1.5">Repeats per Prompt</label>
          <input
            type="number"
            min={1}
            max={5}
            value={repeats}
            onChange={(e) => setRepeats(e.target.value)}
            className="nr-input w-full px-3 py-2 tabular-nums"
          />
        </div>
      </div>

      {latest ? (
        <div className="space-y-7 pt-2 border-t nr-divider">
          <div className="flex flex-wrap items-center gap-3 text-[12px] text-[var(--text-secondary)]">
            <span>Mode: <strong className="font-mono text-[var(--text-primary)]">{latest.mode}</strong></span>
            <span className="tabular-nums">• Runs: <strong>{latest.total_queries}</strong></span>
            {latest.quality_warning && (
              <StatusBadge status="warning" labelOverride="Adaptive quality >5 pts below Baseline" />
            )}
          </div>

          <MetricStrip
            items={[
              { label: 'Latency Difference', value: `${latest.latency_reduction_pct}%` },
              { label: 'Token Difference', value: `${latest.token_reduction_pct}%` },
              { label: 'Baseline Avg Quality', value: latest.baseline_avg_quality },
              { label: 'Adaptive Avg Quality', value: latest.neuroroute_avg_quality },
            ]}
          />

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <Card className="p-4">
              <div className="text-[12px] font-medium text-[var(--text-secondary)] mb-3">
                Latency & Quality Comparison
              </div>
              <div className="h-56">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={[
                    { metric: 'Avg Latency (ms)', Baseline: latest.baseline_avg_latency_ms, Adaptive: latest.neuroroute_avg_latency_ms },
                    { metric: 'Success Rate (%)', Baseline: latest.baseline_success_rate_pct, Adaptive: latest.neuroroute_success_rate_pct },
                    { metric: 'Avg Quality', Baseline: latest.baseline_avg_quality, Adaptive: latest.neuroroute_avg_quality },
                  ]}>
                    <CartesianGrid vertical={false} stroke={gridStroke} />
                    <XAxis dataKey="metric" stroke={tickFill} fontSize={11} axisLine={false} tickLine={false} />
                    <YAxis stroke={tickFill} fontSize={11} axisLine={false} tickLine={false} />
                    <Tooltip contentStyle={tooltipStyle} />
                    <Legend />
                    <Bar dataKey="Baseline" fill="#555E6D" radius={[3, 3, 0, 0]} />
                    <Bar dataKey="Adaptive" fill="#6B91E8" radius={[3, 3, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </Card>

            <Card className="p-4">
              <div className="text-[12px] font-medium text-[var(--text-secondary)] mb-3">
                Token Breakdown
              </div>
              <div className="h-56">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={[
                    { metric: 'Total Tokens', Baseline: latest.baseline_total_tokens, Adaptive: latest.neuroroute_total_tokens },
                    { metric: 'Input Tokens', Baseline: latest.baseline_input_tokens, Adaptive: latest.neuroroute_input_tokens },
                    { metric: 'Output Tokens', Baseline: latest.baseline_output_tokens, Adaptive: latest.neuroroute_output_tokens },
                  ]}>
                    <CartesianGrid vertical={false} stroke={gridStroke} />
                    <XAxis dataKey="metric" stroke={tickFill} fontSize={11} axisLine={false} tickLine={false} />
                    <YAxis stroke={tickFill} fontSize={11} axisLine={false} tickLine={false} />
                    <Tooltip contentStyle={tooltipStyle} />
                    <Legend />
                    <Bar dataKey="Baseline" fill="#555E6D" radius={[3, 3, 0, 0]} />
                    <Bar dataKey="Adaptive" fill="#43B581" radius={[3, 3, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </Card>
          </div>

          <div className="text-[12px] space-y-1 text-[var(--text-muted)] pt-2 border-t nr-divider">
            <div className="font-medium text-[var(--text-secondary)]">Calculation Methodology & Metric Classification</div>
            <div>• Measured: End-to-End Latency (ms), Prompt/Completion/Total Tokens, Model Calls, Success Rate</div>
            <div>• Estimated: Cost (USD from configured model pricing), Quality Score (Multi-Signal Evaluation)</div>
            <div className="font-mono text-[11px]">
              Configuration: Baseline={latest.config_snapshot?.baseline_model || 'N/A'} | Adaptive Fast={latest.config_snapshot?.fast_model || 'N/A'} | Repeats={latest.config_snapshot?.repeats || 1}
            </div>
          </div>

          {Array.isArray(latest.per_prompt) && latest.per_prompt.length > 0 && (
            <div className="space-y-2.5">
              <h2 className="text-[14px] font-medium text-[var(--text-primary)]">Raw Per-Prompt Benchmark Results</h2>
              <Card className="overflow-hidden">
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-[12px]">
                    <thead className="bg-[var(--bg-elevated)] text-[var(--text-secondary)] text-[11px] uppercase">
                      <tr>
                        <th className="px-4 py-2.5 font-medium">Prompt</th>
                        <th className="px-4 py-2.5 font-medium">Adaptive Model</th>
                        <th className="px-4 py-2.5 font-medium text-right">Base / Adapt Latency</th>
                        <th className="px-4 py-2.5 font-medium text-right">Base / Adapt Tokens</th>
                        <th className="px-4 py-2.5 font-medium text-right">Base / Adapt Quality</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[var(--border-subtle)] tabular-nums">
                      {latest.per_prompt.map((row, idx) => (
                        <tr key={idx}>
                          <td className="px-4 py-2.5 truncate max-w-xs" title={row.error || row.query}>
                            {row.query}
                            {row.error && <div className="text-[11px] text-[var(--status-error)] truncate">{row.error}</div>}
                          </td>
                          <td className="px-4 py-2.5 font-mono text-[var(--brand-primary)]">{row.selected_model}</td>
                          <td className="px-4 py-2.5 text-right">{row.baseline_latency_ms}ms / {row.neuroroute_latency_ms}ms</td>
                          <td className="px-4 py-2.5 text-right">{row.baseline_tokens} / {row.neuroroute_tokens}</td>
                          <td className="px-4 py-2.5 text-right">{row.baseline_quality} / {row.neuroroute_quality}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </Card>
            </div>
          )}
        </div>
      ) : (
        <EmptyState
          icon={FlaskConical}
          title="No benchmark data available"
          description="Click Run Benchmark above to execute identical prompts through Baseline mode and NeuroRoute Adaptive mode."
        />
      )}
    </div>
  );
}
