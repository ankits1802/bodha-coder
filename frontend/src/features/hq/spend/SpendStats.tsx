import { StatCell, StatGrid } from "@/components/ui/StatGrid";
import type { HqExpenditure } from "@/lib/api/types";
import { formatCount, formatMoney, formatUnitCost } from "@/lib/format";
import { HQ_TEXT } from "../strings";

const words = HQ_TEXT.spend;

export function SpendStats({ report }: { report: HqExpenditure }) {
  const { totals, file_reads: reads, other_calls: others } = report;
  const unpriced = totals.unpriced_analyses > 0 ? words.unpriced(totals.unpriced_analyses, report.unpriced_models) : undefined;
  const fileReads = reads.reads > 0 ? words.fileReads(formatMoney(reads.cost_usd), reads.reads) : undefined;
  const { rule_drafts: drafts, evaluations, file_splits: splits } = others;
  const otherCost = formatMoney(drafts.cost_usd + evaluations.cost_usd + splits.cost_usd);
  const otherCalls = drafts.calls + evaluations.calls + splits.calls > 0 ? words.otherCalls(otherCost, drafts.calls, evaluations.calls, splits.calls) : undefined;
  const costNote = [unpriced, fileReads, otherCalls].filter(Boolean).join(" · ") || undefined;
  return (
    <StatGrid label={words.totalsLabel} columns={6}>
      <StatCell label={words.stats.cost} value={formatMoney(totals.cost_usd)} note={costNote} />
      <StatCell label={words.stats.costPerNote} value={formatUnitCost(totals.cost_per_note_usd)} />
      <StatCell label={words.stats.notes} value={formatCount(totals.notes)} />
      <StatCell label={words.stats.analyses} value={formatCount(totals.analyses)} />
      <StatCell label={words.stats.inputTokens} value={formatCount(totals.input_tokens)} />
      <StatCell label={words.stats.outputTokens} value={formatCount(totals.output_tokens)} />
    </StatGrid>
  );
}
