import type { CostlyNote, HqExpenditure, PracticeSpend, ProviderSpend, SpendFigures } from "@/lib/api/types";

function figures(
  analyses: number,
  notes: number,
  inputTokens: number,
  outputTokens: number,
  cost: number,
  perNote: number | null,
  unpriced: number,
): SpendFigures {
  return {
    analyses,
    notes,
    input_tokens: inputTokens,
    output_tokens: outputTokens,
    cost_usd: cost,
    cost_per_note_usd: perNote,
    unpriced_analyses: unpriced,
  };
}

const VARGA: ProviderSpend = { id: "v-varga", name: "Elena Varga", ...figures(3, 1, 1_220_000, 150_000, 1.06, 1.06, 0) };
const HADDAD: ProviderSpend = { id: "v-haddad", name: "Omar Haddad", ...figures(2, 2, 130_000, 16_000, 0.08, null, 1) };
const RUIZ: ProviderSpend = { id: "v-ruiz", name: "Ana Ruiz", ...figures(1, 1, 2_000_000, 0, 1, 1, 0) };

const LAKESIDE: PracticeSpend = {
  id: "p-lakeside",
  name: "Lakeside",
  plan: "per_chart",
  chart_rate_cents: 75,
  ...figures(5, 3, 1_350_000, 166_000, 1.14, null, 1),
  providers: [VARGA, HADDAD],
  work: [
    { project_id: null, project_name: null, ...figures(3, 2, 1_220_000, 150_000, 1.06, null, 1) },
    { project_id: "project-1", project_name: "Two-year chart review", ...figures(2, 1, 130_000, 16_000, 0.08, 0.08, 0) },
  ],
};

const HILLSIDE: PracticeSpend = {
  id: "p-hillside",
  name: "Hillside, PC",
  plan: "per_chart",
  chart_rate_cents: 20,
  ...figures(1, 1, 2_000_000, 0, 1, 1, 0),
  providers: [RUIZ],
  work: [{ project_id: null, project_name: null, ...figures(1, 1, 2_000_000, 0, 1, 1, 0) }],
};

export const COSTLY_HILLSIDE: CostlyNote = {
  note_id: "5f1c9a7e-2b4d-4e8f-9a1b-3c5d7e9f1a2b",
  practice_id: "p-hillside",
  practice_name: "Hillside",
  provider_name: "Noor Patel",
  reads: 1,
  input_tokens: 2_000_000,
  output_tokens: 0,
  cost_usd: 1,
  last_read_at: "2026-11-06T08:00:00Z",
};

export const NO_CALLS = { calls: 0, input_tokens: 0, output_tokens: 0, cost_usd: 0, unpriced_calls: 0 };

export const NOVEMBER_SPEND: HqExpenditure = {
  from: "2026-11-01",
  to: "2026-11-28",
  time_zone: "UTC",
  totals: figures(6, 4, 3_350_000, 166_000, 2.14, null, 1),
  practices: [LAKESIDE, HILLSIDE],
  unpriced_models: ["gemini-unlisted"],
  file_reads: { reads: 180, input_tokens: 540_000, output_tokens: 54_000, cost_usd: 0.43, unpriced_reads: 0 },
  other_calls: { rule_drafts: NO_CALLS, evaluations: NO_CALLS, file_splits: NO_CALLS },
  costly: { threshold_usd: 0.2, total: 1, items: [COSTLY_HILLSIDE] },
};

const QUIET: PracticeSpend = {
  id: "p-quiet",
  name: "Quiet Creek",
  plan: "trial",
  chart_rate_cents: null,
  ...figures(0, 0, 0, 0, 0, null, 0),
  providers: [],
  work: [],
};

export const WITH_QUIET_PRACTICE: HqExpenditure = { ...NOVEMBER_SPEND, practices: [LAKESIDE, HILLSIDE, QUIET] };

export const NO_SPEND: HqExpenditure = {
  ...NOVEMBER_SPEND,
  totals: figures(0, 0, 0, 0, 0, null, 0),
  practices: [],
  unpriced_models: [],
  file_reads: { reads: 0, input_tokens: 0, output_tokens: 0, cost_usd: 0, unpriced_reads: 0 },
};
