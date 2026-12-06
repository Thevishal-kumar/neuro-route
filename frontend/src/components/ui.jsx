import React from 'react';
import { Loader2 } from 'lucide-react';

export function Card({ children, className = '' }) {
  return <div className={`rounded-lg nr-surface ${className}`}>{children}</div>;
}

export function PageHeader({ title, subtitle, actions }) {
  return (
    <div className="flex flex-wrap items-end justify-between gap-4 pb-5 border-b nr-divider">
      <div>
        <h1 className="text-[22px] font-semibold tracking-tight leading-snug text-[var(--text-primary)]">
          {title}
        </h1>
        {subtitle && (
          <p className="text-[13px] text-[var(--text-secondary)] mt-1">{subtitle}</p>
        )}
      </div>
      {actions && <div className="flex items-center gap-2.5">{actions}</div>}
    </div>
  );
}

export function MetricStrip({ items = [] }) {
  return (
    <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-y-4 gap-x-6 py-2">
      {items.map((item, idx) => (
        <div key={idx} className="space-y-1">
          <div className="text-[12px] text-[var(--text-muted)]">{item.label}</div>
          <div
            className={`text-[20px] font-semibold tracking-tight tabular-nums ${
              item.unavailable ? 'text-[var(--text-muted)] text-[14px]' : 'text-[var(--text-primary)]'
            }`}
          >
            {item.unavailable ? 'Unavailable' : item.value}
          </div>
          {item.hint && <div className="text-[11px] text-[var(--text-muted)]">{item.hint}</div>}
        </div>
      ))}
    </div>
  );
}

export function MetricCard({ label, value, description, unavailable = false }) {
  return (
    <div className="py-2 space-y-1">
      <div className="text-[12px] text-[var(--text-muted)]">{label}</div>
      <div
        className={`text-[20px] font-semibold tracking-tight tabular-nums ${
          unavailable ? 'text-[var(--text-muted)] text-[14px]' : 'text-[var(--text-primary)]'
        }`}
      >
        {unavailable ? 'Unavailable' : value}
      </div>
      {description && <div className="text-[11.5px] text-[var(--text-muted)] leading-snug">{description}</div>}
    </div>
  );
}

const STATUS_META = {
  completed: { color: 'var(--status-success)', label: 'Completed' },
  running: { color: 'var(--brand-primary)', label: 'Running', spinning: true },
  retrying: { color: 'var(--status-warning)', label: 'Retrying', spinning: true },
  escalated: { color: 'var(--status-warning)', label: 'Escalated' },
  failed: { color: 'var(--status-error)', label: 'Failed' },
  error: { color: 'var(--status-error)', label: 'Error' },
  skipped: { color: 'var(--text-muted)', label: 'Skipped' },
  waiting: { color: 'var(--text-muted)', label: 'Waiting' },
  pending: { color: 'var(--text-muted)', label: 'Pending' },
  unavailable: { color: 'var(--text-disabled)', label: 'Unavailable' },
  info: { color: 'var(--status-info)', label: 'Info' },
  warning: { color: 'var(--status-warning)', label: 'Warning' },
};

export function StatusBadge({ status, labelOverride }) {
  const key = (status || 'pending').toLowerCase();
  const cfg = STATUS_META[key] || STATUS_META.pending;
  return (
    <span className="inline-flex items-center gap-1.5 text-[12px] font-medium" style={{ color: cfg.color }}>
      {cfg.spinning ? (
        <Loader2 className="w-3 h-3 animate-spin shrink-0" />
      ) : (
        <span className="w-1.5 h-1.5 rounded-full shrink-0" style={{ backgroundColor: cfg.color }} />
      )}
      <span>{labelOverride || cfg.label}</span>
    </span>
  );
}

const CALL_TYPE_META = {
  http_api: { color: 'var(--status-info)', label: 'API Request' },
  external_groq: { color: 'var(--brand-primary)', label: 'AI Model Call' },
  internal_python: { color: 'var(--text-secondary)', label: 'Orchestration' },
  mongodb: { color: 'var(--status-success)', label: 'Record Storage' },
};

export function CallTypeBadge({ callType }) {
  const cfg = CALL_TYPE_META[callType] || CALL_TYPE_META.internal_python;
  return (
    <span
      className="inline-flex items-center px-2 py-0.5 rounded text-[11px] font-mono border"
      style={{
        color: cfg.color,
        borderColor: 'var(--border-default)',
        backgroundColor: 'var(--bg-elevated)',
      }}
    >
      {cfg.label}
    </span>
  );
}

export function EmptyState({ icon: Icon, title, description, action }) {
  return (
    <div className="py-12 px-4 text-center flex flex-col items-center justify-center gap-2 border border-dashed rounded-lg nr-divider">
      {Icon && <Icon className="w-5 h-5 text-[var(--text-muted)]" />}
      <div className="text-[13.5px] font-medium text-[var(--text-primary)]">{title}</div>
      {description && <p className="text-[12.5px] text-[var(--text-secondary)] max-w-md">{description}</p>}
      {action && <div className="mt-2">{action}</div>}
    </div>
  );
}

export function ToastContainer({ toasts, onDismiss }) {
  if (!toasts.length) return null;
  return (
    <div className="fixed bottom-4 right-4 z-50 space-y-2 max-w-sm">
      {toasts.map((t) => (
        <div
          key={t.id}
          role="status"
          className="px-3.5 py-2.5 rounded-md border text-[12px] flex items-center justify-between gap-3"
          style={{
            backgroundColor: 'var(--bg-elevated)',
            borderColor: t.type === 'error' ? 'var(--status-error)' : 'var(--border-strong)',
            color: 'var(--text-primary)',
          }}
        >
          <span>{t.message}</span>
          <button
            aria-label="Dismiss notification"
            onClick={() => onDismiss(t.id)}
            className="text-[var(--text-muted)] hover:text-[var(--text-primary)] px-1"
          >
            ✕
          </button>
        </div>
      ))}
    </div>
  );
}

export function ConfirmModal({ open, title, message, confirmLabel = 'Confirm', onConfirm, onCancel }) {
  if (!open) return null;
  return (
    <div className="fixed inset-0 z-50 bg-black/55 flex items-center justify-center p-4">
      <Card className="max-w-md w-full p-5 space-y-4">
        <h3 className="text-[15px] font-semibold text-[var(--text-primary)]">{title}</h3>
        <p className="text-[13px] text-[var(--text-secondary)]">{message}</p>
        <div className="flex justify-end gap-2.5">
          <button onClick={onCancel} className="nr-btn-secondary px-3.5 py-1.5 text-[12px]">
            Cancel
          </button>
          <button
            onClick={onConfirm}
            className="px-3.5 py-1.5 rounded-md text-[12px] font-medium text-white"
            style={{ backgroundColor: 'var(--status-error)' }}
          >
            {confirmLabel}
          </button>
        </div>
      </Card>
    </div>
  );
}
