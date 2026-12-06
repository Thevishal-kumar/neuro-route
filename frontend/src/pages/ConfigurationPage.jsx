import React, { useEffect, useState } from 'react';
import { RefreshCw, Save } from 'lucide-react';
import { Card, PageHeader, StatusBadge } from '../components/ui';

export default function ConfigurationPage({ config, health, compliance, onSaveConfig, onReconnectDb }) {
  const initialPolicy = config?.custom_config?.active_policy || 'balanced';
  const initialRetries = config?.custom_config?.max_retries ?? 2;
  const initialTime = config?.custom_config?.max_time_ms ?? 15000;
  const initialTokens = config?.custom_config?.max_tokens ?? 6000;
  const initialAccept = config?.custom_config?.accept_threshold ?? 75;
  const initialBlockInj = Boolean(config?.custom_config?.block_prompt_injection);

  const [policy, setPolicy] = useState(initialPolicy);
  const [retries, setRetries] = useState(initialRetries);
  const [maxTimeMs, setMaxTimeMs] = useState(initialTime);
  const [maxTokens, setMaxTokens] = useState(initialTokens);
  const [acceptThresh, setAcceptThresh] = useState(initialAccept);
  const [blockInjection, setBlockInjection] = useState(initialBlockInj);
  const [dirty, setDirty] = useState(false);
  const [validationErr, setValidationErr] = useState('');

  useEffect(() => {
    if (dirty || !config?.custom_config) return;
    setPolicy(config.custom_config.active_policy || 'balanced');
    setRetries(config.custom_config.max_retries ?? 2);
    setMaxTimeMs(config.custom_config.max_time_ms ?? 15000);
    setMaxTokens(config.custom_config.max_tokens ?? 6000);
    setAcceptThresh(config.custom_config.accept_threshold ?? 75);
    setBlockInjection(Boolean(config.custom_config.block_prompt_injection));
  }, [config, dirty]);

  const handleSave = async () => {
    if (retries < 0 || retries > 5) {
      setValidationErr('Max retry attempts must be between 0 and 5.');
      return;
    }
    if (acceptThresh < 0 || acceptThresh > 100) {
      setValidationErr('Confidence threshold must be between 0 and 100.');
      return;
    }
    setValidationErr('');
    await onSaveConfig({
      active_policy: policy,
      max_retries: Number(retries),
      max_time_ms: Number(maxTimeMs),
      max_tokens: Number(maxTokens),
      accept_threshold: Number(acceptThresh),
      block_prompt_injection: Boolean(blockInjection),
    });
    setDirty(false);
  };

  return (
    <div className="space-y-8">
      <PageHeader
        title="Configuration"
        subtitle="Manage execution policies, budget guardrails, retry limits, and provider connectivity."
        actions={
          <button onClick={handleSave} className="nr-btn-primary px-4 py-1.5 text-[13px] flex items-center gap-2">
            <Save className="w-3.5 h-3.5" /> Save Settings
          </button>
        }
      />

      {dirty && (
        <div role="status" className="text-[12px] text-[var(--status-warning)]">
          You have unsaved configuration changes.
        </div>
      )}

      {validationErr && (
        <div role="alert" className="text-[12px] text-[var(--status-error)]">
          {validationErr}
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-8">
        <div className="space-y-4">
          <h2 className="text-[14px] font-medium text-[var(--text-primary)]">Execution Policies & Budgets</h2>
          <div className="space-y-3 text-[12px]">
            <div>
              <label htmlFor="cfg-policy" className="text-[var(--text-secondary)] block mb-1">
                Default Execution Policy
              </label>
              <select
                id="cfg-policy"
                value={policy}
                onChange={(e) => { setPolicy(e.target.value); setDirty(true); }}
                className="nr-input w-full px-3 py-2"
              >
                <option value="speed_priority">Speed Priority</option>
                <option value="balanced">Balanced Execution</option>
                <option value="quality_priority">Quality Priority</option>
                <option value="token_economy">Token Economy</option>
              </select>
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label htmlFor="cfg-time" className="text-[var(--text-secondary)] block mb-1">Time Budget (ms)</label>
                <input id="cfg-time" type="number" min={1000} max={120000} value={maxTimeMs} onChange={(e) => { setMaxTimeMs(e.target.value); setDirty(true); }} className="nr-input w-full px-3 py-2 tabular-nums" />
              </div>
              <div>
                <label htmlFor="cfg-tokens" className="text-[var(--text-secondary)] block mb-1">Token Budget</label>
                <input id="cfg-tokens" type="number" min={500} max={100000} value={maxTokens} onChange={(e) => { setMaxTokens(e.target.value); setDirty(true); }} className="nr-input w-full px-3 py-2 tabular-nums" />
              </div>
            </div>
          </div>
        </div>

        <div className="space-y-4">
          <h2 className="text-[14px] font-medium text-[var(--text-primary)]">Thresholds & Recovery</h2>
          <div className="space-y-3 text-[12px]">
            <div>
              <label htmlFor="cfg-accept" className="text-[var(--text-secondary)] block mb-1">Confidence Accept Threshold (0–100)</label>
              <input id="cfg-accept" type="number" min={0} max={100} value={acceptThresh} onChange={(e) => { setAcceptThresh(e.target.value); setDirty(true); }} className="nr-input w-full px-3 py-2 tabular-nums" />
            </div>
            <div>
              <label htmlFor="cfg-retries" className="text-[var(--text-secondary)] block mb-1">Max Retry Attempts (0–5)</label>
              <input id="cfg-retries" type="number" min={0} max={5} value={retries} onChange={(e) => { setRetries(e.target.value); setDirty(true); }} className="nr-input w-full px-3 py-2 tabular-nums" />
            </div>
            <label className="flex items-center gap-2 pt-1 cursor-pointer text-[var(--text-secondary)]">
              <input type="checkbox" checked={blockInjection} onChange={(e) => { setBlockInjection(e.target.checked); setDirty(true); }} />
              <span>Block flagged prompt-injection inputs automatically</span>
            </label>
          </div>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-8 pt-6 border-t nr-divider">
        <div className="space-y-3">
          <h2 className="text-[14px] font-medium text-[var(--text-primary)]">Configured AI Models</h2>
          <div className="divide-y divide-[var(--border-subtle)] text-[12px]">
            <div className="flex justify-between py-2"><span className="text-[var(--text-muted)]">Fast Model</span><span className="font-mono">{config?.models?.fast_model || '—'}</span></div>
            <div className="flex justify-between py-2"><span className="text-[var(--text-muted)]">Advanced Model</span><span className="font-mono">{config?.models?.advanced_model || '—'}</span></div>
            <div className="flex justify-between py-2"><span className="text-[var(--text-muted)]">Verification Model</span><span className="font-mono">{config?.models?.verification_model || '—'}</span></div>
          </div>
        </div>

        <div className="space-y-3">
          <h2 className="text-[14px] font-medium text-[var(--text-primary)]">System Connectivity</h2>
          <div className="divide-y divide-[var(--border-subtle)] text-[12px]">
            <div className="flex items-center justify-between py-2 gap-2">
              <span className="text-[var(--text-secondary)]">Execution Records Storage</span>
              <div className="flex items-center gap-2">
                <StatusBadge status={health?.database?.mongodb === 'connected' ? 'completed' : 'warning'} labelOverride={health?.database?.mongodb === 'connected' ? 'Connected' : 'Local Fallback'} />
                {health?.database?.mongodb !== 'connected' && onReconnectDb && (
                  <button
                    type="button"
                    onClick={onReconnectDb}
                    className="nr-btn-secondary px-2 py-1 text-[11px] flex items-center gap-1"
                  >
                    <RefreshCw className="w-3 h-3" /> Reconnect
                  </button>
                )}
              </div>
            </div>
            <div className="flex items-center justify-between py-2">
              <span className="text-[var(--text-secondary)]">AI Model Provider</span>
              <StatusBadge status={config?.providers?.groq_configured ? 'completed' : 'warning'} labelOverride={config?.providers?.groq_configured ? 'Live' : 'Demo Mode'} />
            </div>
          </div>
        </div>
      </div>

      <div className="space-y-3 pt-6 border-t nr-divider">
        <h2 className="text-[14px] font-medium text-[var(--text-primary)]">Capability Coverage Matrix</h2>
        <Card className="overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-[12px]">
              <thead className="bg-[var(--bg-elevated)] text-[var(--text-secondary)] text-[11px] uppercase">
                <tr>
                  <th className="px-4 py-2.5 font-medium">ID</th>
                  <th className="px-4 py-2.5 font-medium">Capability</th>
                  <th className="px-4 py-2.5 font-medium">Status</th>
                  <th className="px-4 py-2.5 font-medium">Verification Evidence</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--border-subtle)]">
                {compliance.map((c) => (
                  <tr key={c.id}>
                    <td className="px-4 py-2.5 font-mono text-[var(--brand-primary)]">{c.id}</td>
                    <td className="px-4 py-2.5 font-medium">{c.requirement}</td>
                    <td className="px-4 py-2.5">
                      <StatusBadge
                        status={c.status === 'Implemented' ? 'completed' : c.status === 'Simulated' || c.status === 'Partial' ? 'warning' : 'failed'}
                        labelOverride={c.status}
                      />
                    </td>
                    <td className="px-4 py-2.5 text-[var(--text-secondary)]">{c.supporting_evidence}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      </div>
    </div>
  );
}
