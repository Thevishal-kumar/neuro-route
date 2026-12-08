import React, { Suspense, lazy, useEffect, useState } from 'react';
import {
  Activity, Cpu, ShieldAlert, FlaskConical, FileText, Settings,
  Play, History, Network, PanelLeftClose, PanelLeftOpen, Menu, X, Sun, Moon, Search
} from 'lucide-react';
import * as api from './services/api';
import { StatusBadge, ToastContainer } from './components/ui';

const OverviewPage = lazy(() => import('./pages/OverviewPage'));
const LiveExecutionPage = lazy(() => import('./pages/LiveExecutionPage'));
const RoutingIntelligencePage = lazy(() => import('./pages/RoutingIntelligencePage'));
const ApiTracingPage = lazy(() => import('./pages/ApiTracingPage'));
const RagExplorerPage = lazy(() => import('./pages/RagExplorerPage'));
const ExecutionHistoryPage = lazy(() => import('./pages/ExecutionHistoryPage'));
const BenchmarkLabPage = lazy(() => import('./pages/BenchmarkLabPage'));
const ReliabilitySecurityPage = lazy(() => import('./pages/ReliabilitySecurityPage'));
const ConfigurationPage = lazy(() => import('./pages/ConfigurationPage'));

const NAV_GROUPS = [
  {
    group: 'WORKSPACE',
    items: [
      { id: 'overview', label: 'Overview', icon: Activity },
      { id: 'live', label: 'Live Execution', icon: Play },
      { id: 'history', label: 'Execution History', icon: History },
    ],
  },
  {
    group: 'INTELLIGENCE',
    items: [
      { id: 'routing', label: 'Routing Intelligence', icon: Cpu },
      { id: 'rag', label: 'RAG Explorer', icon: FileText },
      { id: 'benchmarks', label: 'Benchmark Lab', icon: FlaskConical },
    ],
  },
  {
    group: 'OBSERVABILITY',
    items: [
      { id: 'tracing', label: 'Service Activity', icon: Network },
      { id: 'reliability', label: 'Reliability & Security', icon: ShieldAlert },
    ],
  },
  {
    group: 'SYSTEM',
    items: [{ id: 'config', label: 'Configuration', icon: Settings }],
  },
];

export default function App() {
  const [page, setPage] = useState('overview');
  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [theme, setTheme] = useState(() => {
    try {
      return localStorage.getItem('neuroroute_theme') || 'dark';
    } catch {
      return 'dark';
    }
  });
  const [globalSearch, setGlobalSearch] = useState('');
  const [toasts, setToasts] = useState([]);

  // Backend state
  const [overview, setOverview] = useState(null);
  const [performance, setPerformance] = useState([]);
  const [health, setHealth] = useState(null);
  const [executions, setExecutions] = useState([]);
  const [modelStats, setModelStats] = useState([]);
  const [decisions, setDecisions] = useState([]);
  const [docs, setDocs] = useState([]);
  const [ragEvals, setRagEvals] = useState([]);
  const [benchmarks, setBenchmarks] = useState([]);
  const [reliability, setReliability] = useState([]);
  const [config, setConfig] = useState(null);
  const [compliance, setCompliance] = useState([]);

  // Live Execution state
  const [query, setQuery] = useState('What is object-oriented programming?');
  const [modality, setModality] = useState('text');
  const [policyPreset, setPolicyPreset] = useState('balanced');
  const [maxCost, setMaxCost] = useState(0.10);
  const [maxTokens, setMaxTokens] = useState(6000);
  const [acceptThresh, setAcceptThresh] = useState(75);
  const [forceEsc, setForceEsc] = useState(false);
  const [selectedDocIds, setSelectedDocIds] = useState([]);
  const [loading, setLoading] = useState(false);
  const [errorMsg, setErrorMsg] = useState('');
  const [result, setResult] = useState(null);
  const [events, setEvents] = useState([]);

  // History & Replay state
  const [histLoading, setHistLoading] = useState(true);
  const [histSearch, setHistSearch] = useState('');
  const [histStatus, setHistStatus] = useState('');
  const [histComplexity, setHistComplexity] = useState('');
  const [replayExec, setReplayExec] = useState(null);
  const [replayEvents, setReplayEvents] = useState([]);
  const [replayStep, setReplayStep] = useState(0);
  const [isPlaying, setIsPlaying] = useState(false);
  const [compareIds, setCompareIds] = useState({ a: '', b: '' });
  const [compareData, setCompareData] = useState({ a: null, b: null });

  const [benchLoading, setBenchLoading] = useState(false);
  const [relSeverity, setRelSeverity] = useState('');

  useEffect(() => {
    document.documentElement.classList.toggle('light', theme === 'light');
    document.documentElement.classList.toggle('dark', theme === 'dark');
    try {
      localStorage.setItem('neuroroute_theme', theme);
    } catch {
      // ignore storage errors
    }
  }, [theme]);

  const addToast = (message, type = 'success') => {
    const id = Date.now() + Math.random();
    setToasts((prev) => [...prev, { id, message, type }]);
    setTimeout(() => setToasts((prev) => prev.filter((t) => t.id !== id)), 4000);
  };

  const toggleTheme = () => setTheme((t) => (t === 'dark' ? 'light' : 'dark'));

  const refreshData = async () => {
    try {
      const results = await Promise.allSettled([
        api.getOverview(),
        api.getPerformanceAnalytics(),
        api.getHealth(),
        api.getExecutions({ limit: 200, search: histSearch, status: histStatus, complexity: histComplexity }),
        api.getModelAnalytics(),
        api.getRoutingDecisions(),
        api.getDocuments(),
        api.getRagEvaluations(),
        api.getBenchmarks(),
        api.getReliabilityEvents({ severity: relSeverity }),
        api.getConfig(),
        api.getCompliance(),
      ]);
      const val = (idx) => (results[idx]?.status === 'fulfilled' ? results[idx].value : undefined);
      if (val(0) !== undefined) setOverview(val(0));
      if (val(1) !== undefined) setPerformance(val(1));
      if (val(2) !== undefined) setHealth(val(2));
      if (val(3) !== undefined) setExecutions(val(3));
      if (val(4) !== undefined) setModelStats(val(4));
      if (val(5) !== undefined) setDecisions(val(5));
      if (val(6) !== undefined) setDocs(val(6));
      if (val(7) !== undefined) setRagEvals(val(7));
      if (val(8) !== undefined) setBenchmarks(val(8));
      if (val(9) !== undefined) setReliability(val(9));
      if (val(10) !== undefined) setConfig(val(10));
      if (val(11) !== undefined) setCompliance(val(11));
    } catch (e) {
      console.error('Failed to load NeuroRoute data:', e);
    } finally {
      setHistLoading(false);
    }
  };

  useEffect(() => {
    const t = setTimeout(refreshData, 120);
    return () => clearTimeout(t);
  }, [histSearch, histStatus, histComplexity, relSeverity]);

  // Keep refreshing softly if any execution is currently pending or running in the background
  useEffect(() => {
    const hasInFlight = executions.some((e) => e.status === 'running' || e.status === 'pending');
    if (!hasInFlight) return;
    const id = setInterval(refreshData, 2000);
    return () => clearInterval(id);
  }, [executions]);

  useEffect(() => {
    if (!isPlaying || !replayEvents.length) return;
    const timer = setInterval(() => {
      setReplayStep((s) => {
        if (s + 1 >= replayEvents.length) {
          setIsPlaying(false);
          return s;
        }
        return s + 1;
      });
    }, 900);
    return () => clearInterval(timer);
  }, [isPlaying, replayEvents]);

  const executePayload = async (payload) => {
    setLoading(true);
    setErrorMsg('');
    setResult(null);
    setEvents([]);
    try {
      const { execution_id } = await api.startQueryAsync(payload);

      await new Promise((resolve) => {
        const es = new EventSource(`/api/v1/executions/${execution_id}/events/stream`);
        es.onmessage = (msg) => {
          try {
            const ev = JSON.parse(msg.data);
            setEvents((prev) => (prev.some((x) => x.event_id === ev.event_id) ? prev : [...prev, ev]));
            if (ev.event_type === 'execution_completed' || ev.event_type === 'execution_terminated') {
              es.close();
              resolve(ev);
            }
          } catch {
            // ignore parse issues
          }
        };
        es.onerror = () => {
          es.close();
          resolve(null);
        };
      });

      const res = await api.getAsyncResult(execution_id);
      if (res && res.routing_plan) {
        setResult(res);
        addToast(`Execution ${res.execution_id} completed via ${res.routing_plan.selected_model}`);
      } else {
        throw new Error('Execution terminated before completion');
      }
      refreshData();
    } catch (e) {
      const msg = e?.response?.data?.detail || e.message || 'Execution failed';
      setErrorMsg(msg);
      addToast(msg, 'error');
      refreshData();
    } finally {
      setLoading(false);
    }
  };

  const handleRunQuery = () => {
    if (!query.trim()) return;
    executePayload({
      query,
      modality,
      document_ids: selectedDocIds,
      policy_preset: policyPreset,
      budget: { max_cost_usd: Number(maxCost), max_tokens: Number(maxTokens) },
      thresholds: { accept_threshold: Number(acceptThresh), verify_threshold: 55 },
      force_low_confidence_demo: forceEsc,
    });
  };

  const handleRunDemoScenario = async (sc) => {
    setQuery(sc.prompt);
    setPolicyPreset(sc.policy);
    setMaxCost(sc.maxCost);
    setMaxTokens(sc.maxTokens);
    let docIds = [];
    if (sc.seedRag) {
      const seeded = await api.seedDemoDocuments();
      docIds = (seeded.documents || []).map((d) => d.document_id);
      addToast('Indexed sample authentication documents for RAG demo');
    }
    await executePayload({
      query: sc.prompt,
      modality: 'text',
      document_ids: docIds,
      policy_preset: sc.policy,
      budget: { max_cost_usd: sc.maxCost, max_tokens: sc.maxTokens },
      thresholds: { accept_threshold: Number(acceptThresh), verify_threshold: 55 },
      force_low_confidence_demo: false,
    });
  };

  const openReplay = async (id) => {
    const [detail, evs] = await Promise.all([api.getExecutionDetail(id), api.getExecutionEvents(id)]);
    setReplayExec(detail);
    setReplayEvents(evs);
    setReplayStep(evs.length ? evs.length - 1 : 0);
    setIsPlaying(false);
    setPage('history');
  };

  const loadTraceEvents = async (id) => {
    const evs = await api.getExecutionEvents(id);
    setEvents(evs);
  };

  const activeGroup = NAV_GROUPS.find((g) => g.items.some((i) => i.id === page));
  const activeItem = activeGroup?.items.find((i) => i.id === page);
  const isHealthy = health?.database?.mongodb === 'connected' && health?.providers?.groq === 'live';

  const renderSidebarContent = () => (
    <div className="flex flex-col h-full">
      <div
        className="h-13 px-4 flex items-center justify-between border-b"
        style={{ borderColor: 'var(--border-subtle)' }}
      >
        {!collapsed && (
          <div className="text-[14px] font-semibold tracking-tight text-[var(--text-primary)]">
            NeuroRoute
          </div>
        )}
        <button
          aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
          title={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
          onClick={() => setCollapsed((c) => !c)}
          className="p-1.5 rounded-md text-[var(--text-secondary)] hover:bg-[var(--bg-hover)] hidden md:block transition"
        >
          {collapsed ? <PanelLeftOpen className="w-4 h-4" /> : <PanelLeftClose className="w-4 h-4" />}
        </button>
      </div>

      <nav aria-label="Main navigation" className="flex-1 p-3 space-y-5 overflow-y-auto">
        {NAV_GROUPS.map((grp) => (
          <div key={grp.group} className="space-y-1">
            {!collapsed && (
              <div className="px-2.5 text-[11px] font-medium tracking-wider text-[var(--text-muted)] uppercase">
                {grp.group}
              </div>
            )}
            {grp.items.map((item) => {
              const Icon = item.icon;
              const active = page === item.id;
              return (
                <button
                  key={item.id}
                  title={collapsed ? item.label : undefined}
                  aria-current={active ? 'page' : undefined}
                  onClick={() => { setPage(item.id); setMobileOpen(false); }}
                  className="w-full flex items-center gap-2.5 px-2.5 py-1.5 rounded-md text-[13px] transition-colors"
                  style={{
                    backgroundColor: active ? 'var(--bg-elevated)' : 'transparent',
                    color: active ? 'var(--text-primary)' : 'var(--text-secondary)',
                    fontWeight: active ? 500 : 400,
                  }}
                >
                  <Icon className="w-4 h-4 shrink-0" />
                  {!collapsed && <span className="truncate">{item.label}</span>}
                </button>
              );
            })}
          </div>
        ))}
      </nav>
    </div>
  );

  return (
    <div className="min-h-screen flex" style={{ backgroundColor: 'var(--bg-app)', color: 'var(--text-primary)' }}>
      {/* Desktop Sidebar */}
      <aside
        className={`hidden md:flex flex-col border-r transition-all duration-150 ${collapsed ? 'w-16' : 'w-60'}`}
        style={{ backgroundColor: 'var(--bg-sidebar)', borderColor: 'var(--border-subtle)' }}
      >
        {renderSidebarContent()}
      </aside>

      {/* Mobile Drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-40 flex md:hidden">
          <div className="fixed inset-0 bg-black/55" onClick={() => setMobileOpen(false)} />
          <aside
            className="relative w-64 h-full border-r z-50"
            style={{ backgroundColor: 'var(--bg-sidebar)', borderColor: 'var(--border-default)' }}
          >
            <button
              aria-label="Close menu"
              onClick={() => setMobileOpen(false)}
              className="absolute top-3.5 right-3 p-1.5 text-[var(--text-secondary)]"
            >
              <X className="w-4 h-4" />
            </button>
            {renderSidebarContent()}
          </aside>
        </div>
      )}

      {/* Main Column */}
      <div className="flex-1 flex flex-col min-w-0">
        {/* Header */}
        <header
          className="h-14 border-b px-4 md:px-6 flex items-center justify-between gap-4"
          style={{ backgroundColor: 'var(--bg-header)', borderColor: 'var(--border-subtle)' }}
        >
          <div className="flex items-center gap-3 min-w-0">
            <button
              aria-label="Open menu"
              onClick={() => setMobileOpen(true)}
              className="p-1.5 rounded-md md:hidden text-[var(--text-secondary)] hover:bg-[var(--bg-hover)]"
            >
              <Menu className="w-5 h-5" />
            </button>
            <nav aria-label="Breadcrumb" className="text-[12px] text-[var(--text-muted)] flex items-center gap-1.5 truncate">
              <span>NeuroRoute</span>
              <span>/</span>
              <span className="hidden sm:inline">{activeGroup?.group}</span>
              <span className="hidden sm:inline">/</span>
              <span className="font-medium text-[var(--text-primary)]">{activeItem?.label}</span>
            </nav>
          </div>

          <div className="flex items-center gap-3">
            <form
              onSubmit={(e) => {
                e.preventDefault();
                setHistSearch(globalSearch);
                setPage('history');
              }}
              className="relative hidden sm:block"
            >
              <Search className="w-3.5 h-3.5 absolute left-2.5 top-2 text-[var(--text-muted)]" />
              <input
                aria-label="Global execution search"
                value={globalSearch}
                onChange={(e) => setGlobalSearch(e.target.value)}
                placeholder="Search execution ID..."
                className="nr-input pl-8 pr-3 py-1 text-[12px] w-48"
              />
            </form>

            <div className="hidden sm:flex items-center">
              
            </div>

            <button
              aria-label="Toggle theme"
              title={theme === 'dark' ? 'Switch to Light Theme' : 'Switch to Dark Theme'}
              onClick={toggleTheme}
              className="nr-btn-secondary p-2"
            >
              {theme === 'dark' ? <Sun className="w-4 h-4" /> : <Moon className="w-4 h-4" />}
            </button>
          </div>
        </header>

        {/* Page Viewport */}
        <main className="flex-1 p-5 md:p-7 overflow-y-auto max-w-7xl w-full mx-auto">
          <Suspense fallback={<div className="p-8 text-[13px] text-[var(--text-secondary)]">Loading view...</div>}>
            {page === 'overview' && (
              <OverviewPage
                overview={overview}
                performance={performance}
                executions={executions}
                modelStats={modelStats}
                health={health}
                onSelectExecution={openReplay}
                theme={theme}
              />
            )}
            {page === 'live' && (
              <LiveExecutionPage
                query={query} setQuery={setQuery}
                policyPreset={policyPreset} setPolicyPreset={setPolicyPreset}
                modality={modality} setModality={setModality}
                maxCost={maxCost} setMaxCost={setMaxCost}
                maxTokens={maxTokens} setMaxTokens={setMaxTokens}
                acceptThresh={acceptThresh} setAcceptThresh={setAcceptThresh}
                forceEsc={forceEsc} setForceEsc={setForceEsc}
                docs={docs}
                selectedDocIds={selectedDocIds}
                setSelectedDocIds={setSelectedDocIds}
                loading={loading} errorMsg={errorMsg} result={result} events={events}
                onRun={handleRunQuery}
                onRunDemoScenario={handleRunDemoScenario}
                onInspectRouting={() => setPage('routing')}
                theme={theme}
              />
            )}
            {page === 'routing' && (
              <RoutingIntelligencePage
                result={result}
                decisions={decisions}
                executions={executions}
                benchmarks={benchmarks}
                onSelectExecutionDetail={(id) => api.getExecutionDetail(id)}
                theme={theme}
              />
            )}
            {page === 'tracing' && (
              <ApiTracingPage events={events} executions={executions} onLoadExecutionEvents={loadTraceEvents} theme={theme} />
            )}
            {page === 'rag' && (
              <RagExplorerPage
                docs={docs}
                ragEvals={ragEvals}
                onUpload={async (e) => {
                  const file = e.target.files?.[0];
                  if (!file) return;
                  await api.uploadDocument(file);
                  addToast(`Indexed "${file.name}"`);
                  refreshData();
                }}
                onDelete={async (id) => {
                  await api.deleteDocument(id);
                  addToast('Document removed');
                  refreshData();
                }}
                onInspectRag={(q) => api.inspectRagQuery({ query: q })}
                onEvaluateRag={async (q, docId) => {
                  await api.evaluateRag({ cases: [{ query: q, expected_document_id: docId }], k: 3 });
                  addToast('RAG evaluation completed');
                  refreshData();
                }}
                theme={theme}
              />
            )}
            {page === 'history' && (
              <ExecutionHistoryPage
                executions={executions}
                histLoading={histLoading}
                histSearch={histSearch} setHistSearch={setHistSearch}
                histStatus={histStatus} setHistStatus={setHistStatus}
                histComplexity={histComplexity} setHistComplexity={setHistComplexity}
                replayExec={replayExec} replayEvents={replayEvents}
                replayStep={replayStep} setReplayStep={setReplayStep}
                isPlaying={isPlaying} setIsPlaying={setIsPlaying}
                onOpenReplay={openReplay}
                onDeleteExecution={async (id) => {
                  await api.deleteExecution(id);
                  if (replayExec?.execution?.execution_id === id) setReplayExec(null);
                  addToast('Execution record deleted');
                  refreshData();
                }}
                compareIds={compareIds} setCompareIds={setCompareIds}
                compareData={compareData}
                onCompare={async () => {
                  const [da, db] = await Promise.all([api.getExecutionDetail(compareIds.a), api.getExecutionDetail(compareIds.b)]);
                  setCompareData({ a: da, b: db });
                }}
                theme={theme}
              />
            )}
            {page === 'benchmarks' && (
              <BenchmarkLabPage
                benchmarks={benchmarks}
                benchLoading={benchLoading}
                onRunBenchmark={async ({ customPrompts, repeats, policyPreset: benchPolicy }) => {
                  setBenchLoading(true);
                  try {
                    const payload = {
                      limit: 8,
                      repeats: Number(repeats),
                      policy_preset: benchPolicy || 'balanced',
                      ...(customPrompts.trim() ? { custom_prompts: customPrompts.split('\n').map((s) => s.trim()).filter(Boolean) } : {}),
                    };
                    await api.runBenchmark(payload);
                    addToast('Benchmark comparison completed');
                    refreshData();
                  } finally {
                    setBenchLoading(false);
                  }
                }}
                theme={theme}
              />
            )}
            {page === 'reliability' && (
              <ReliabilitySecurityPage events={reliability} relSeverity={relSeverity} setRelSeverity={setRelSeverity} theme={theme} />
            )}
            {page === 'config' && (
              <ConfigurationPage
                config={config}
                health={health}
                compliance={compliance}
                onSaveConfig={async (payload) => {
                  await api.updateConfig(payload);
                  addToast('Configuration saved');
                  refreshData();
                }}
                onReconnectDb={async () => {
                  const res = await api.reconnectDb();
                  addToast(
                    res.mongodb_connected ? 'MongoDB Atlas connected' : 'MongoDB unavailable; staying in Local Fallback',
                    res.mongodb_connected ? 'success' : 'error'
                  );
                  refreshData();
                }}
                theme={theme}
              />
            )}
          </Suspense>
        </main>
      </div>

      <ToastContainer toasts={toasts} onDismiss={(id) => setToasts((prev) => prev.filter((t) => t.id !== id))} />
    </div>
  );
}
