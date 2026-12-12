import { ProgressBar } from "@/components/ui/ProgressBar";
import { StatCell, StatGrid } from "@/components/ui/StatGrid";
import type { AuditProjectDetail } from "@/lib/api/types";
import { formatCount, formatMoney, formatPercent } from "@/lib/format";
import { agreement, levelCorrectShare, revertNote, shareOfRead, timeLeft } from "../auditFacts";
import { AUDIT_TEXT } from "../strings";

const words = AUDIT_TEXT.project;

export function ProjectProgress({ project }: { project: AuditProjectDetail }) {
  const { read, total, failed } = project.figures;
  const left = timeLeft(project.minutes_left);
  return (
    <section aria-label={words.progressLabel} className="flex flex-col gap-2">
      <div className="flex flex-wrap items-baseline justify-between gap-3 text-subhead">
        <span className="font-semibold tabular-nums">{words.progress(read, total)}</span>
        {left ? <span className="text-secondary">{left}</span> : null}
      </div>
      <ProgressBar label={words.progressLabel} value={read} max={total} />
      {failed > 0 ? <span className="text-footnote text-bad-text">{words.failed(failed)}</span> : null}
    </section>
  );
}

export function ProjectFigures({ project }: { project: AuditProjectDetail }) {
  const figures = project.figures;
  const coder = agreement(figures);
  return (
    <StatGrid label={words.figuresLabel} size="lg">
      <StatCell label={words.levelCorrect} value={formatPercent(levelCorrectShare(figures))} note={words.notes(figures.level_correct)} />
      <StatCell label={words.billedHigher} value={formatCount(figures.billed_higher)} note={shareOfRead(figures.billed_higher, figures)} />
      <StatCell label={words.billedLower} value={formatCount(figures.billed_lower)} note={shareOfRead(figures.billed_lower, figures)} />
      <StatCell label={words.revert} value={formatMoney(figures.revert)} note={revertNote(figures)} />
      <StatCell label={words.agreement} value={coder.value} note={coder.note} />
    </StatGrid>
  );
}
