import React, { useState } from 'react';
import { Upload, Trash2, FileText, ChevronDown, ChevronRight } from 'lucide-react';
import { Card, ConfirmModal, EmptyState, PageHeader, StatusBadge } from '../components/ui';

const STAGES = [
  { id: 'query', title: '1. Query Preparation', desc: 'Normalizes the user question for document search.' },
  { id: 'dense', title: '2. Document Relevance Matching', desc: 'Matches query terms against uploaded document passages.' },
  { id: 'bm25', title: '3. Keyword Matching', desc: 'Scores exact phrase and keyword overlap across uploaded passages.' },
  { id: 'rrf', title: '4. Relevance Ranking', desc: 'Combines matching signals to rank the strongest supporting passages.' },
  { id: 'select', title: '5. Context Selection & Answer Generation', desc: 'Supplies top-ranked passages to the selected AI model.' },
];

export default function RagExplorerPage({ docs, ragEvals, onUpload, onDelete, onInspectRag, onEvaluateRag }) {
  const [ragQuery, setRagQuery] = useState('');
  const [ragTrace, setRagTrace] = useState(null);
  const [openStage, setOpenStage] = useState('query');
  const [evalQuery, setEvalQuery] = useState('');
  const [evalDocId, setEvalDocId] = useState('');
  const [confirmDoc, setConfirmDoc] = useState(null);

  return (
    <div className="space-y-6">
      <PageHeader
        title="RAG Explorer"
        subtitle="Manage knowledge documents, inspect retrieved passages, and measure retrieval quality."
        actions={
          <label className="nr-btn-primary px-4 py-1.5 text-[13px] cursor-pointer flex items-center gap-2">
            <Upload className="w-3.5 h-3.5" /> Upload Document
            <input type="file" accept=".pdf,.docx,.txt" onChange={onUpload} className="hidden" />
          </label>
        }
      />

      <div className="space-y-2">
        <h2 className="text-[14px] font-medium text-[var(--text-primary)]">Knowledge Retrieval Process</h2>
        <div className="space-y-1.5">
          {STAGES.map((st) => (
            <div key={st.id} className="rounded-md nr-surface">
              <button
                onClick={() => setOpenStage(openStage === st.id ? null : st.id)}
                className="w-full px-3.5 py-2.5 flex items-center justify-between text-[12px] font-medium text-[var(--text-primary)]"
              >
                <span>{st.title}</span>
                {openStage === st.id ? <ChevronDown className="w-4 h-4 text-[var(--text-muted)]" /> : <ChevronRight className="w-4 h-4 text-[var(--text-muted)]" />}
              </button>
              {openStage === st.id && <div className="px-3.5 pb-3 text-[12px] text-[var(--text-secondary)]">{st.desc}</div>}
            </div>
          ))}
        </div>
      </div>

      <div className="space-y-2.5 pt-2 border-t nr-divider">
        <h2 className="text-[14px] font-medium text-[var(--text-primary)]">Uploaded Documents ({docs.length})</h2>
        <Card className="overflow-hidden">
          {docs.length ? (
            <div className="divide-y divide-[var(--border-subtle)]">
              {docs.map((d) => (
                <div key={d.document_id} className="p-3.5 flex items-center justify-between text-[13px]">
                  <div>
                    <div className="font-medium text-[var(--text-primary)]">{d.filename}</div>
                    <div className="text-[12px] text-[var(--text-secondary)] tabular-nums">{d.chunk_count} passages • {d.status}</div>
                  </div>
                  <button
                    aria-label={`Delete ${d.filename}`}
                    title={`Delete ${d.filename}`}
                    onClick={() => setConfirmDoc(d)}
                    className="p-2 rounded-md text-[var(--status-error)] hover:bg-[var(--bg-hover)] transition"
                  >
                    <Trash2 className="w-4 h-4" />
                  </button>
                </div>
              ))}
            </div>
          ) : (
            <div className="p-6 text-center text-[12px] text-[var(--text-muted)]">
              No documents uploaded yet. Upload a PDF, DOCX, or TXT file above.
            </div>
          )}
        </Card>
      </div>

      <Card className="p-5 space-y-4">
        <div className="text-[13px] font-medium text-[var(--text-primary)]">Test Passage Retrieval</div>
        <div className="flex gap-2">
          <input
            aria-label="Test retrieval query"
            value={ragQuery}
            onChange={(e) => setRagQuery(e.target.value)}
            placeholder="Enter a question to inspect retrieved passages..."
            className="nr-input flex-1 px-3.5 py-2 text-[13px]"
          />
          <button
            onClick={async () => ragQuery.trim() && setRagTrace(await onInspectRag(ragQuery))}
            disabled={!ragQuery.trim()}
            className="nr-btn-primary px-4 py-2 text-[13px] disabled:opacity-50"
          >
            Search Passages
          </button>
        </div>

        {ragTrace && (
          <div className="space-y-2.5 text-[12px]">
            <div className="text-[var(--text-muted)] tabular-nums">
              Retrieved in {ragTrace.retrieval_duration_ms} ms across {ragTrace.total_indexed_chunks} passages
            </div>
            {ragTrace.selected_chunks.map((c) => (
              <div key={c.id} className="p-3 nr-elevated rounded-md space-y-1.5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-medium text-[var(--brand-primary)]">Rank #{c.rank} • {c.filename}</span>
                  <StatusBadge status={c.included ? 'completed' : 'skipped'} labelOverride={c.included ? 'Selected' : 'Not selected'} />
                </div>
                <p className="text-[var(--text-primary)] leading-relaxed">{c.content}</p>
                <div className="text-[var(--text-muted)] text-[11px] tabular-nums">
                  Keyword Score: {c.bm25_score} • Relevance Score: {c.dense_score} • Combined Rank: {c.hybrid_score}
                </div>
              </div>
            ))}
            {!ragTrace.selected_chunks.length && (
              <EmptyState icon={FileText} title="Insufficient evidence" description="No matching passages found in uploaded documents." />
            )}
          </div>
        )}
      </Card>

      <Card className="p-5 space-y-4">
        <div className="text-[13px] font-medium text-[var(--text-primary)]">Retrieval Quality Evaluation (Recall@K & MRR)</div>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-2.5 text-[12px]">
          <input value={evalQuery} onChange={(e) => setEvalQuery(e.target.value)} placeholder="Evaluation test query..." className="nr-input px-3 py-2" />
          <select value={evalDocId} onChange={(e) => setEvalDocId(e.target.value)} className="nr-input px-3 py-2">
            <option value="">Expected document...</option>
            {docs.map((d) => <option key={d.document_id} value={d.document_id}>{d.filename}</option>)}
          </select>
          <button
            onClick={() => evalQuery && evalDocId && onEvaluateRag(evalQuery, evalDocId)}
            disabled={!evalQuery || !evalDocId}
            className="nr-btn-primary px-4 py-2 font-medium disabled:opacity-50"
          >
            Evaluate Retrieval
          </button>
        </div>
        {ragEvals.slice(0, 3).map((ev) => (
          <div key={ev.evaluation_id} className="text-[12px] p-3 nr-elevated rounded-md flex justify-between tabular-nums">
            <span className="font-mono text-[var(--brand-primary)]">{ev.evaluation_id}</span>
            <span>Recall@{ev.k}: <strong>{ev.recall_at_k}</strong> • MRR: <strong>{ev.mrr}</strong></span>
          </div>
        ))}
      </Card>

      <ConfirmModal
        open={Boolean(confirmDoc)}
        title="Delete Document?"
        message={`Remove "${confirmDoc?.filename}" and its ${confirmDoc?.chunk_count} indexed passages? This cannot be undone.`}
        confirmLabel="Delete Document"
        onCancel={() => setConfirmDoc(null)}
        onConfirm={() => {
          onDelete(confirmDoc.document_id);
          setConfirmDoc(null);
        }}
      />
    </div>
  );
}
