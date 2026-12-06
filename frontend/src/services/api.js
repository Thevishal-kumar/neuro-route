import axios from 'axios';

const api = axios.create({
  baseURL: '/api/v1',
  timeout: 45000,
});

export const runQuery = (payload) => api.post('/query', payload).then((r) => r.data);
export const startQueryAsync = (payload) => api.post('/query/start', payload).then((r) => r.data);
export const getAsyncResult = (id) => api.get(`/executions/${id}/result`).then((r) => r.data);
export const seedDemoDocuments = () => api.post('/documents/seed-demo').then((r) => r.data);
export const getOverview = () => api.get('/analytics/overview').then((r) => r.data);
export const getPerformanceAnalytics = () => api.get('/analytics/performance').then((r) => r.data);
export const getHealth = () => api.get('/models/health').then((r) => r.data);
export const getModelAnalytics = () => api.get('/analytics/models').then((r) => r.data);
export const getExecutions = (params = {}) => api.get('/executions', { params }).then((r) => r.data);
export const getExecutionDetail = (id) => api.get(`/executions/${id}`).then((r) => r.data);
export const deleteExecution = (id) => api.delete(`/executions/${id}`).then((r) => r.data);
export const getExecutionEvents = (id) => api.get(`/executions/${id}/events`).then((r) => r.data);
export const getRoutingPolicies = () => api.get('/routing/policies').then((r) => r.data);
export const getRoutingDecisions = () => api.get('/routing/decisions').then((r) => r.data);
export const getReliabilityEvents = (params = {}) => api.get('/reliability/events', { params }).then((r) => r.data);
export const runBenchmark = (payload = { limit: 8, repeats: 1 }) =>
  api.post(`/benchmarks/run?limit=${payload.limit || 8}`, payload).then((r) => r.data);
export const getBenchmarks = () => api.get('/benchmarks').then((r) => r.data);
export const getDocuments = () => api.get('/documents').then((r) => r.data);
export const uploadDocument = (file) => {
  const form = new FormData();
  form.append('file', file);
  return api.post('/documents/upload', form).then((r) => r.data);
};
export const deleteDocument = (id) => api.delete(`/documents/${id}`).then((r) => r.data);
export const inspectRagQuery = (payload) => api.post('/rag/query', payload).then((r) => r.data);
export const evaluateRag = (payload) => api.post('/rag/evaluate', payload).then((r) => r.data);
export const getRagEvaluations = () => api.get('/rag/evaluations').then((r) => r.data);
export const getConfig = () => api.get('/config').then((r) => r.data);
export const updateConfig = (payload) => api.put('/config', payload).then((r) => r.data);
export const reconnectDb = () => api.post('/system/reconnect-db').then((r) => r.data);
export const getCompliance = () => api.get('/compliance').then((r) => r.data);

export default api;
