import { ToneDot } from "@/components/ui/StatusDot";
import type { BilledSource, Finding } from "@/lib/api/types";
import { FORMAT_WORDS, formatMoneyChange } from "@/lib/format";
import { sourceCaption } from "../billedCode";
import { emDetail, findingStatus, textValue, type FindingStatus } from "../findings";
import { REVIEW_TEXT } from "../strings";
import { VERDICT_TONES, isConfirmed, visitLevel, type VisitLevel } from "../visitLevel";
import { SectionLabel } from "./SectionLabel";

const WORDS = REVIEW_TEXT.hero;

export function heroStatus(em: Finding, level: VisitLevel | null): FindingStatus {
  const verdict = level?.verdict;
  return verdict ? { tone: VERDICT_TONES[verdict], label: REVIEW_TEXT.level.verdicts[verdict] } : findingStatus(em);
}

export function decisionSummary(em: Finding): string | null {
  const detail = emDetail(em);
  if (detail.basis === "Time" && detail.timeMinutes !== null) return REVIEW_TEXT.mdm.time(detail.timeMinutes);
  const level = textValue(em.detail.mdm_level);
  return level ? WORDS.decisionMaking(level) : null;
}

function CodedBy({ em, source }: { em: Finding; source: BilledSource | null }) {
  if (!em.code_before) return null;
  const caption = sourceCaption(source);
  return (
    <div className="flex flex-col items-end gap-1.5 rounded-panel bg-muted-panel px-4.5 py-3.5">
      <SectionLabel as="p">{WORDS.codedBy}</SectionLabel>
      <p className="m-0 font-display text-hero-sm leading-none font-semibold tracking-display tabular-nums">{em.code_before}</p>
      {caption ? <p className="m-0 text-footnote text-secondary">{caption}</p> : null}
      {em.amount_change ? (
        <p className="m-0 text-body text-secondary tabular-nums">{REVIEW_TEXT.amountChange(formatMoneyChange(em.amount_change))}</p>
      ) : null}
    </div>
  );
}

export function OverviewHero({ em, source = null }: { em: Finding; source?: BilledSource | null }) {
  const status = heroStatus(em, visitLevel(em));
  const confirmed = isConfirmed(em);
  const shown = confirmed ? em.code_after : em.code_before;
  const summary = decisionSummary(em);
  return (
    <section aria-label={REVIEW_TEXT.level.title} className="flex flex-wrap items-end justify-between gap-x-6 gap-y-4">
      <div className="flex min-w-0 flex-col gap-1.5">
        <SectionLabel as="p">{confirmed ? WORDS.suggested : WORDS.billedCode}</SectionLabel>
        <p className="m-0 font-display text-display-lg leading-none font-semibold tracking-display tabular-nums sm:text-hero">{shown ?? FORMAT_WORDS.empty}</p>
        <p className="m-0 mt-1.5 flex flex-wrap items-center gap-x-2 gap-y-1 text-body-lg">
          <ToneDot tone={status.tone} />
          <span className="font-semibold">{status.label}</span>
          {summary ? <span className="text-secondary">· {summary}</span> : null}
        </p>
      </div>
      {confirmed ? <CodedBy em={em} source={source} /> : null}
    </section>
  );
}
