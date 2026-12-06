import React, { useMemo, useState } from 'react';
import ReactFlow, { Controls } from 'reactflow';
import 'reactflow/dist/style.css';
import { X, ArrowRight, Search, ChevronDown, ChevronRight, GitBranch } from 'lucide-react';
import { CallTypeBadge, EmptyState, StatusBadge } from '../components/ui';

const STATUS_HEX = {
  completed: '#43B581',
  escalated: '#D9A441',
  skipped: '#737D8D',
  failed: '#DC666B',
  running: '#6B91E8',
  retrying: '#D9A441',
  pending: '#555E6D',
};

const COMPONENT_META = {
  input_norm: { desc: 'Identifies input type (text, image, or audio) and prepares the request.', role: 'Input Processing', category: 'input', callType: 'internal_python' },
  complexity: { desc: 'Evaluates how demanding the query is and what capabilities it needs.', role: 'Complexity Analysis', category: 'intelligence', callType: 'internal_python' },
  router: { desc: 'Selects the best AI model and decides whether retrieval or tools are needed.', role: 'Routing Decision', category: 'intelligence', callType: 'internal_python' },
  rag: { desc: 'Searches uploaded documents and selects relevant supporting passages.', role: 'Knowledge Retrieval', category: 'rag', callType: 'internal_python' },
  tool: { desc: 'Runs safe deterministic calculations for math and financial queries.', role: 'Tool Execution', category: 'execution', callType: 'internal_python' },
  generator: { desc: 'Generates the response using the selected AI model.', role: 'AI Model Inference', category: 'execution', callType: 'external_groq' },
  confidence: { desc: 'Evaluates answer relevance, completeness, supporting evidence, and consistency.', role: 'Confidence Check', category: 'evaluation', callType: 'internal_python' },
  verifier: { desc: 'Checks the generated answer against retrieved evidence and tool outputs.', role: 'Answer Verification', category: 'evaluation', callType: 'internal_python' },
  escalation_advanced: { desc: 'Escalates low-confidence responses to a higher-capability AI model.', role: 'Model Escalation', category: 'evaluation', callType: 'external_groq' },
};

const FRIENDLY_NAMES = {
  input_norm: 'Input Normalization',
  complexity: 'Complexity Estimator',
  router: 'Adaptive Routing',
  rag: 'Knowledge Retrieval',
  tool: 'Tool Execution',
  generator: 'Model Inference',
  confidence: 'Confidence Check',
  verifier: 'Answer Verification',
  escalation_advanced: 'Escalated Inference',
};

export default function ExecutionGraphView({ nodes = [], edges = [], plannedGraph = null, nodeDecisions = [], events = [], isReplay = false, activeNodeId = null, theme = 'dark' }) {
  const [tab, setTab] = useState('graph');
  const [graphMode, setGraphMode] = useState('actual');
  const [selectedNode, setSelectedNode] = useState(null);
  const [selectedEdge, setSelectedEdge] = useState(null);
  const [showDetails, setShowDetails] = useState(false);
  const [search, setSearch] = useState('');
  const [catFilter, setCatFilter] = useState('all');

  const activeNodes = graphMode === 'planned' && plannedGraph?.nodes?.length ? plannedGraph.nodes : nodes;
  const activeEdges = graphMode === 'planned' && plannedGraph?.edges?.length ? plannedGraph.edges : edges;

  const filteredNodes = useMemo(() => {
    return activeNodes.filter((n) => {
      const meta = COMPONENT_META[n.node_id] || { category: n.component_type };
      const matchSearch = n.component_name.toLowerCase().includes(search.toLowerCase());
      const matchCat = catFilter === 'all' || meta.category.includes(catFilter) || n.component_type === catFilter;
      return matchSearch && matchCat;
    });
  }, [activeNodes, search, catFilter]);

  const rfNodes = useMemo(() => {
    const surfaceBg = theme === 'light' ? '#FFFFFF' : '#191E28';
    const textMain = theme === 'light' ? '#16191F' : '#E5E9F0';
    const textMuted = theme === 'light' ? '#6C7585' : '#737D8D';
    return filteredNodes.map((n, idx) => {
      const isHighlighted = activeNodeId && n.node_id === activeNodeId;
      const isSelected = selectedNode && selectedNode.node_id === n.node_id;
      const borderCol = isHighlighted || isSelected ? '#6B91E8' : (STATUS_HEX[n.status] || '#2A303C');
      return {
        id: n.node_id,
        position: { x: (idx % 3) * 265 + 30, y: Math.floor(idx / 3) * 115 + 30 },
        data: {
          raw: n,
          label: (
            <div className="text-left text-[12px] space-y-1">
              <div className="font-medium truncate" style={{ color: textMain }}>{n.component_name}</div>
              <div className="flex items-center justify-between text-[11px] tabular-nums" style={{ color: textMuted }}>
                <span className="uppercase">{n.status}</span>
                <span>{n.latency_ms} ms</span>
              </div>
            </div>
          ),
        },
        style: {
          background: surfaceBg,
          border: `1.5px solid ${borderCol}`,
          borderRadius: '6px',
          padding: '10px 12px',
          width: 224,
          opacity: n.status === 'skipped' ? 0.65 : 1,
        },
      };
    });
  }, [filteredNodes, activeNodeId, selectedNode, theme]);

  const rfEdges = useMemo(() => {
    const strokeCol = theme === 'light' ? '#C5CDD9' : '#373F4E';
    return activeEdges.map((e, idx) => {
      const targetNode = activeNodes.find((n) => n.node_id === e.target_node);
      const isActive = targetNode?.status === 'running';
      return {
        id: `e-${idx}-${e.source_node}-${e.target_node}`,
        source: e.source_node,
        target: e.target_node,
        animated: isActive,
        data: e,
        style: { stroke: isActive ? '#6B91E8' : strokeCol, strokeWidth: 1.5 },
      };
    });
  }, [activeEdges, activeNodes, theme]);

  const selectById = (nid) => {
    const found = activeNodes.find((n) => n.node_id === nid);
    if (found) {
      setSelectedEdge(null);
      setSelectedNode(found);
    }
  };

  if (!activeNodes.length) {
    return (
      <EmptyState
        icon={GitBranch}
        title="No execution workflow yet"
        description="Submit a query above or replay a past execution from Execution History to see how NeuroRoute processed it."
      />
    );
  }

  const prevIds = selectedNode ? activeEdges.filter((e) => e.target_node === selectedNode.node_id).map((e) => e.source_node) : [];
  const nextIds = selectedNode ? activeEdges.filter((e) => e.source_node === selectedNode.node_id).map((e) => e.target_node) : [];
  const nodeMeta = selectedNode ? (COMPONENT_META[selectedNode.node_id] || {}) : {};

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2">
          <div className="flex gap-1 p-1 rounded-md nr-surface text-[12px]">
            {[
              { id: 'graph', label: 'Execution Workflow' },
              { id: 'decisions', label: 'Step Decisions' },
              { id: 'timeline', label: 'Timeline' },
              { id: 'trace', label: 'Activity Log' },
            ].map((t) => (
              <button
                key={t.id}
                onClick={() => setTab(t.id)}
                className="px-3 py-1 rounded font-medium transition-colors"
                style={{
                  backgroundColor: tab === t.id ? 'var(--bg-elevated)' : 'transparent',
                  color: tab === t.id ? 'var(--text-primary)' : 'var(--text-muted)',
                }}
              >
                {t.label}
              </button>
            ))}
          </div>

          {tab === 'graph' && plannedGraph?.nodes?.length > 0 && (
            <div className="flex gap-1 p-1 rounded-md nr-surface text-[12px]">
              <button
                onClick={() => setGraphMode('actual')}
                className="px-2.5 py-1 rounded font-medium transition-colors"
                style={{
                  backgroundColor: graphMode === 'actual' ? 'var(--bg-elevated)' : 'transparent',
                  color: graphMode === 'actual' ? 'var(--text-primary)' : 'var(--text-muted)',
                }}
              >
                Executed
              </button>
              <button
                onClick={() => setGraphMode('planned')}
                className="px-2.5 py-1 rounded font-medium transition-colors"
                style={{
                  backgroundColor: graphMode === 'planned' ? 'var(--bg-elevated)' : 'transparent',
                  color: graphMode === 'planned' ? 'var(--text-primary)' : 'var(--text-muted)',
                }}
              >
                Planned
              </button>
            </div>
          )}
        </div>

        {isReplay && <StatusBadge status="warning" labelOverride="Historical Replay Mode" />}

        {tab === 'graph' && (
          <div className="flex items-center gap-2 text-[12px]">
            <div className="relative">
              <Search className="w-3.5 h-3.5 absolute left-2.5 top-2 text-[var(--text-muted)]" />
              <input
                aria-label="Search workflow steps"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Search step..."
                className="nr-input pl-8 pr-2.5 py-1 text-[12px]"
              />
            </div>
            <select
              aria-label="Filter steps by category"
              value={catFilter}
              onChange={(e) => setCatFilter(e.target.value)}
              className="nr-input px-2.5 py-1 text-[12px]"
            >
              <option value="all">All Categories</option>
              <option value="intelligence">Routing & Analysis</option>
              <option value="rag">Knowledge Retrieval</option>
              <option value="execution">Model & Tools</option>
              <option value="evaluation">Evaluation</option>
            </select>
          </div>
        )}
      </div>

      {tab === 'graph' && (
        <div
          className="relative h-[450px] w-full rounded-lg overflow-hidden flex border"
          style={{ backgroundColor: 'var(--bg-app)', borderColor: 'var(--border-default)' }}
        >
          <div className="flex-1 h-full">
            <ReactFlow
              nodes={rfNodes}
              edges={rfEdges}
              onNodeClick={(_, node) => { setSelectedEdge(null); setSelectedNode(node.data.raw); }}
              onEdgeClick={(_, edge) => { setSelectedNode(null); setSelectedEdge(edge.data); }}
              fitView
            >
              <Controls />
            </ReactFlow>
          </div>

          {selectedNode && (
            <div
              className="w-80 border-l p-4 overflow-y-auto text-[12px] space-y-4"
              style={{ backgroundColor: 'var(--bg-surface)', borderColor: 'var(--border-default)' }}
            >
              <div className="flex items-start justify-between gap-2">
                <div>
                  <h4 className="font-semibold text-[14px] text-[var(--text-primary)]">{selectedNode.component_name}</h4>
                  <div className="mt-1"><StatusBadge status={selectedNode.status} /></div>
                </div>
                <button aria-label="Close step details" onClick={() => setSelectedNode(null)} className="text-[var(--text-muted)] hover:text-[var(--text-primary)] p-1">
                  <X className="w-4 h-4" />
                </button>
              </div>

              <p className="text-[var(--text-secondary)] leading-relaxed">{nodeMeta.desc || 'Executed workflow step.'}</p>

              <div className="grid grid-cols-2 gap-2 p-2.5 rounded-md nr-elevated tabular-nums">
                <div>
                  <div className="text-[11px] text-[var(--text-muted)]">Duration</div>
                  <div className="font-medium text-[var(--text-primary)]">{selectedNode.latency_ms} ms</div>
                </div>
                <div>
                  <div className="text-[11px] text-[var(--text-muted)]">Tokens</div>
                  <div className="font-medium text-[var(--text-primary)]">{selectedNode.tokens || 0}</div>
                </div>
              </div>

              {selectedNode.input_ref && (
                <div>
                  <div className="text-[var(--text-secondary)] mb-1 font-medium">Input</div>
                  <div className="p-2.5 rounded-md nr-elevated text-[var(--text-primary)]">{selectedNode.input_ref}</div>
                </div>
              )}

              {selectedNode.output_ref && (
                <div>
                  <div className="text-[var(--text-secondary)] mb-1 font-medium">Output</div>
                  <div className="p-2.5 rounded-md nr-elevated text-[var(--text-primary)]">{selectedNode.output_ref}</div>
                </div>
              )}

              {selectedNode.error_details && (
                <div className="p-2.5 rounded-md border text-[var(--status-error)]" style={{ borderColor: 'var(--status-error)' }}>
                  {selectedNode.error_details}
                </div>
              )}

              {(prevIds.length > 0 || nextIds.length > 0) && (
                <div className="pt-2 border-t nr-divider space-y-1.5">
                  <div className="text-[var(--text-secondary)] font-medium">Connected Steps</div>
                  <div className="flex flex-wrap gap-1.5">
                    {prevIds.map((pid) => (
                      <button key={pid} onClick={() => selectById(pid)} className="nr-btn-secondary px-2 py-1 text-[11px]">
                        ← {FRIENDLY_NAMES[pid] || pid}
                      </button>
                    ))}
                    {nextIds.map((nid) => (
                      <button key={nid} onClick={() => selectById(nid)} className="nr-btn-secondary px-2 py-1 text-[11px] text-[var(--brand-primary)]">
                        {FRIENDLY_NAMES[nid] || nid} →
                      </button>
                    ))}
                  </div>
                </div>
              )}

              <div className="pt-2 border-t nr-divider">
                <button
                  onClick={() => setShowDetails((s) => !s)}
                  className="flex items-center gap-1.5 text-[var(--text-secondary)] hover:text-[var(--text-primary)] font-medium"
                >
                  {showDetails ? <ChevronDown className="w-3.5 h-3.5" /> : <ChevronRight className="w-3.5 h-3.5" />}
                  Details
                </button>
                {showDetails && (
                  <div className="mt-2 space-y-1.5 text-[11px] p-2.5 rounded-md nr-elevated">
                    <div><span className="text-[var(--text-muted)]">Interaction:</span> <CallTypeBadge callType={nodeMeta.callType || 'internal_python'} /></div>
                    <div><span className="text-[var(--text-muted)]">Role:</span> <span className="text-[var(--text-primary)]">{nodeMeta.role || selectedNode.component_type}</span></div>
                  </div>
                )}
              </div>
            </div>
          )}

          {selectedEdge && (
            <div
              className="w-80 border-l p-4 overflow-y-auto text-[12px] space-y-3"
              style={{ backgroundColor: 'var(--bg-surface)', borderColor: 'var(--border-default)' }}
            >
              <div className="flex items-center justify-between">
                <div className="font-semibold text-[14px] text-[var(--text-primary)]">Transition Details</div>
                <button aria-label="Close transition details" onClick={() => setSelectedEdge(null)} className="text-[var(--text-muted)] hover:text-[var(--text-primary)]">
                  <X className="w-4 h-4" />
                </button>
              </div>
              <div className="flex items-center gap-2 p-2.5 rounded-md nr-elevated">
                <span>{FRIENDLY_NAMES[selectedEdge.source_node] || selectedEdge.source_node}</span>
                <ArrowRight className="w-3.5 h-3.5 text-[var(--text-muted)]" />
                <span>{FRIENDLY_NAMES[selectedEdge.target_node] || selectedEdge.target_node}</span>
              </div>
              <div className="text-[var(--text-secondary)]">
                Condition: <span className="text-[var(--text-primary)]">{selectedEdge.condition_label || 'Previous step completed'}</span>
              </div>
            </div>
          )}
        </div>
      )}

      {tab === 'decisions' && (
        <div className="nr-surface rounded-lg overflow-hidden">
          <table className="w-full text-left text-[12px]">
            <thead className="bg-[var(--bg-elevated)] text-[var(--text-secondary)] text-[11px] uppercase">
              <tr>
                <th className="px-4 py-2.5 font-medium">Component</th>
                <th className="px-4 py-2.5 font-medium">Decision</th>
                <th className="px-4 py-2.5 font-medium">Reason</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[var(--border-subtle)]">
              {nodeDecisions.map((d, idx) => (
                <tr key={idx}>
                  <td className="px-4 py-2.5 font-medium">{FRIENDLY_NAMES[d.node_id] || d.node_id}</td>
                  <td className="px-4 py-2.5">
                    <StatusBadge
                      status={d.decision === 'INCLUDED' ? 'completed' : d.decision === 'SKIPPED' ? 'warning' : 'skipped'}
                      labelOverride={d.decision === 'INCLUDED' ? 'Included' : d.decision === 'SKIPPED' ? 'Skipped' : 'Excluded'}
                    />
                  </td>
                  <td className="px-4 py-2.5 text-[var(--text-secondary)]">{d.reason}</td>
                </tr>
              ))}
              {!nodeDecisions.length && (
                <tr><td colSpan={3} className="p-4 text-[var(--text-muted)]">No step decision records for this execution.</td></tr>
              )}
            </tbody>
          </table>
        </div>
      )}

      {tab === 'timeline' && (
        <div className="nr-surface rounded-lg p-4 space-y-2 text-[12px]">
          {events.map((ev) => (
            <div key={ev.event_id} className="flex items-center gap-3 py-1.5 border-b nr-divider last:border-none">
              <span className="font-mono tabular-nums text-[var(--text-muted)] w-20">+{ev.duration_ms}ms</span>
              <CallTypeBadge callType={ev.call_type} />
              <span className="font-medium text-[var(--text-primary)]">{ev.component_name}</span>
              <span className="text-[var(--text-secondary)] truncate">— {ev.output_summary}</span>
            </div>
          ))}
          {!events.length && <div className="text-[var(--text-muted)]">No timeline activity recorded for this run.</div>}
        </div>
      )}

      {tab === 'trace' && (
        <div className="nr-surface rounded-lg overflow-hidden">
          <table className="w-full text-left text-[12px]">
            <thead className="bg-[var(--bg-elevated)] text-[var(--text-secondary)] text-[11px] uppercase">
              <tr>
                <th className="px-4 py-2.5 font-medium">Category</th>
                <th className="px-4 py-2.5 font-medium">Transition</th>
                <th className="px-4 py-2.5 font-medium">Action Performed</th>
                <th className="px-4 py-2.5 font-medium text-right">Duration</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[var(--border-subtle)]">
              {events.map((ev) => (
                <tr key={ev.event_id}>
                  <td className="px-4 py-2.5"><CallTypeBadge callType={ev.call_type} /></td>
                  <td className="px-4 py-2.5 text-[var(--text-primary)]">
                    {(FRIENDLY_NAMES[ev.source_node] || ev.source_node)} → {(FRIENDLY_NAMES[ev.destination_node] || ev.destination_node)}
                  </td>
                  <td className="px-4 py-2.5 text-[var(--text-secondary)]">{ev.output_summary || ev.component_name}</td>
                  <td className="px-4 py-2.5 text-right tabular-nums">{ev.duration_ms} ms</td>
                </tr>
              ))}
              {!events.length && (
                <tr><td colSpan={4} className="p-4 text-[var(--text-muted)]">No activity recorded.</td></tr>
              )}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
