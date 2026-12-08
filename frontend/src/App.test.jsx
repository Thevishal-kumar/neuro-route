import React from 'react';
import { render, screen, fireEvent } from '@testing-library/react';
import { describe, it, expect, vi } from 'vitest';
import OverviewPage from './pages/OverviewPage';
import LiveExecutionPage from './pages/LiveExecutionPage';
import BenchmarkLabPage from './pages/BenchmarkLabPage';
import RoutingIntelligencePage from './pages/RoutingIntelligencePage';

describe('NeuroRoute Frontend Pages', () => {
  it('renders OverviewPage with unavailable state when 0 executions exist', () => {
    render(
      <OverviewPage
        overview={{ total_requests: 0, avg_latency_ms: 0, total_tokens: 0, total_model_calls: 0 }}
        performance={[]}
        executions={[]}
        modelStats={[]}
        health={{ database: { mongodb: 'connected' }, providers: { groq: 'live' } }}
        onSelectExecution={vi.fn()}
        theme="dark"
      />
    );
    expect(screen.getByText('NeuroRoute Overview')).toBeInTheDocument();
    expect(screen.getByText('Unavailable')).toBeInTheDocument();
  });

  it('renders LiveExecutionPage with all 5 Demo Mode scenarios and triggers click', () => {
    const onRunDemo = vi.fn();
    render(
      <LiveExecutionPage
        query="Test"
        setQuery={vi.fn()}
        policyPreset="balanced"
        setPolicyPreset={vi.fn()}
        modality="text"
        setModality={vi.fn()}
        maxCost={0.1}
        setMaxCost={vi.fn()}
        maxTokens={6000}
        setMaxTokens={vi.fn()}
        acceptThresh={75}
        setAcceptThresh={vi.fn()}
        forceEsc={false}
        setForceEsc={vi.fn()}
        loading={false}
        errorMsg=""
        result={null}
        events={[]}
        onRun={vi.fn()}
        onRunDemoScenario={onRunDemo}
        onInspectRouting={vi.fn()}
        theme="dark"
      />
    );
    expect(screen.getByText('1. Simple Question')).toBeInTheDocument();
    expect(screen.getByText('2. Complex Reasoning')).toBeInTheDocument();
    expect(screen.getByText('3. Document RAG')).toBeInTheDocument();
    expect(screen.getByText('4. Tool Calculation')).toBeInTheDocument();
    expect(screen.getByText('5. Strict Token Budget')).toBeInTheDocument();

    fireEvent.click(screen.getByText('4. Tool Calculation'));
    expect(onRunDemo).toHaveBeenCalledTimes(1);
  });

  it('renders BenchmarkLabPage empty state and raw methodology when data exists', () => {
    const { rerender } = render(
      <BenchmarkLabPage benchmarks={[]} benchLoading={false} onRunBenchmark={vi.fn()} theme="dark" />
    );
    expect(screen.getByText('No benchmark data available')).toBeInTheDocument();

    rerender(
      <BenchmarkLabPage
        benchmarks={[{
          benchmark_id: 'bench_1',
          summary_json: {
            mode: 'live_groq',
            total_queries: 2,
            latency_reduction_pct: 40.0,
            token_reduction_pct: 30.0,
            baseline_avg_quality: 88.0,
            neuroroute_avg_quality: 87.5,
            baseline_avg_latency_ms: 1000,
            neuroroute_avg_latency_ms: 600,
            baseline_success_rate_pct: 100,
            neuroroute_success_rate_pct: 100,
            baseline_total_tokens: 500,
            neuroroute_total_tokens: 350,
            baseline_input_tokens: 200,
            neuroroute_input_tokens: 150,
            baseline_output_tokens: 300,
            neuroroute_output_tokens: 200,
            per_prompt: [{ query: 'What is Python?', selected_model: 'openai/gpt-oss-20b', baseline_latency_ms: 1000, neuroroute_latency_ms: 600, baseline_tokens: 500, neuroroute_tokens: 350, baseline_quality: 88, neuroroute_quality: 87.5 }],
          },
        }]}
        benchLoading={false}
        onRunBenchmark={vi.fn()}
        theme="dark"
      />
    );
    expect(screen.getByText('Raw Per-Prompt Benchmark Results')).toBeInTheDocument();
    expect(screen.getByText('What is Python?')).toBeInTheDocument();
  });

  it('renders RoutingIntelligencePage candidate comparison, decision labels, and benchmark comparison', () => {
    render(
      <RoutingIntelligencePage
        result={{
          execution_id: 'exec_test_1',
          query: 'What is Python?',
          total_latency_ms: 420,
          total_tokens: 180,
          estimated_cost_usd: 0.00001,
          termination_reason: 'confidence_accepted',
          is_live_inference: true,
          complexity: {
            complexity_level: 'EASY',
            complexity_score: 22,
            reasoning_requirements: ['direct_recall'],
          },
          routing_plan: {
            selected_model: 'openai/gpt-oss-20b',
            explanation: 'Selected FAST_MODEL for EASY query.',
            reasons: ['Low complexity fits FAST_MODEL.'],
            retrieval_required: false,
            tool_required: false,
            verification_required: false,
            candidate_evaluations: [
              {
                candidate_id: 'model_fast_model',
                label: 'openai/gpt-oss-20b',
                category: 'model',
                model: 'openai/gpt-oss-20b',
                role: 'FAST_MODEL',
                eligible: true,
                meets_requirements: true,
                suitability_score: 90,
                decision_label: 'Selected',
                reasons: ['Complexity was EASY (22/100); Fast Model matched requirements.'],
                estimated_latency_ms: 220,
                estimated_cost_per_1k_usd: 0.00005,
              },
              {
                candidate_id: 'model_advanced_model',
                label: 'openai/gpt-oss-120b',
                category: 'model',
                model: 'openai/gpt-oss-120b',
                role: 'ADVANCED_MODEL',
                eligible: true,
                meets_requirements: true,
                suitability_score: 62,
                decision_label: 'Ranked lower',
                reasons: ['Overkill'],
                estimated_latency_ms: 620,
                estimated_cost_per_1k_usd: 0.00059,
              },
              {
                candidate_id: 'pathway_rag',
                label: 'RAG + openai/gpt-oss-20b',
                category: 'pathway',
                model: 'openai/gpt-oss-20b',
                role: 'RETRIEVAL_AUGMENTED',
                eligible: true,
                meets_requirements: false,
                suitability_score: 20,
                decision_label: 'Not required',
                reasons: ['No external retrieval needed.'],
              },
            ],
            decision_tree: [{ step: 1, rule: 'complexity_check', condition: 'EASY', evaluated_value: 22, threshold: 35, outcome: 'FAST_MODEL' }],
            policy_factors: { complexity_level: 'EASY', policy_preset: 'balanced', budget_max_cost_usd: 0.1, budget_max_tokens: 6000, budget_max_time_ms: 15000 },
          },
        }}
        decisions={[]}
        benchmarks={[{
          benchmark_id: 'bench_test',
          summary_json: {
            mode: 'live_groq',
            config_snapshot: { baseline_model: 'openai/gpt-oss-120b' },
            per_prompt: [{ query: 'What is Python?', selected_model: 'openai/gpt-oss-20b', baseline_latency_ms: 900, neuroroute_latency_ms: 420, baseline_tokens: 300, neuroroute_tokens: 180, baseline_quality: 85, neuroroute_quality: 84 }],
          },
        }]}
        theme="dark"
      />
    );
    expect(screen.getByText('1. Query Understanding')).toBeInTheDocument();
    expect(screen.getByText('2. Candidate Comparison')).toBeInTheDocument();
    expect(screen.getAllByText('openai/gpt-oss-20b').length).toBeGreaterThan(0);
    expect(screen.getAllByText('Ranked lower').length).toBeGreaterThan(0);
    expect(screen.getAllByText('Not required').length).toBeGreaterThan(0);
    expect(screen.getByText(/Overkill/)).toBeInTheDocument();
    expect(screen.getByText(/Baseline \(openai\/gpt-oss-120b\):/)).toBeInTheDocument();
  });
});
