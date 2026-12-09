import { LevelLadder } from "@/components/shared/level-ladder/LevelLadder";
import { ToneDot, type StatusTone } from "@/components/ui/StatusDot";
import type { Finding, VisitLadder } from "@/lib/api/types";
import { FORMAT_WORDS, formatMoneyChange } from "@/lib/format";
import { emDetail, findingStatus, textValue, type FindingStatus } from "../findings";
import { REVIEW_TEXT } from "../strings";
import { VERDICT_TONES, visitLevel, type VisitLevel } from "../visitLevel";
import { LevelMeters } from "./LevelMeters";
import { SectionLabel } from "./SectionLabel";

const WORDS = REVIEW_TEXT.hero;

interface OverviewHeroProps {
  em: Finding;
  ladder: VisitLadder | null;
}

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

function Figures({ em, confirmed }: { em: Finding; confirmed: boolean }) {
  const struck = confirmed && em.code_before && em.code_before !== em.code_after ? em.code_before : null;
  if (!struck && !em.amount_change) return null;
  return (
    <div className="flex flex-col items-end gap-1 pb-1.5 text-body-lg">
      {struck ? (
        <span className="text-secondary">
          {WORDS.billed} <s className="font-semibold text-label decoration-2 tabular-nums">{struck}</s>
        </span>
      ) : null}
      {em.amount_change ? <span className="tabular-nums">{REVIEW_TEXT.amountChange(formatMoneyChange(em.amount_change))}</span> : null}
    </div>
  );
}

function HeroLadder({ ladder, em, suggested, tone }: { ladder: VisitLadder; em: Finding; suggested: string | null; tone: StatusTone }) {
  return (
    <div className="flex flex-col gap-3.5">
      <SectionLabel>{ladder.family}</SectionLabel>
      <LevelLadder
        label={WORDS.ladderLabel(ladder.family)}
        codes={ladder.levels.map((level) => level.code)}
        billed={em.code_before}
        suggested={suggested}
        tone={tone}
        names={WORDS.roles}
      />
    </div>
  );
}

export function OverviewHero({ em, ladder }: OverviewHeroProps) {
  const level = visitLevel(em);
  const status = heroStatus(em, level);
  const confirmed = em.action !== "review" && em.code_after !== null;
  const shown = confirmed ? em.code_after : em.code_before;
  const summary = decisionSummary(em);
  const meters = level?.rows.filter((row) => row.element !== "time") ?? [];
  return (
    <section aria-label={REVIEW_TEXT.level.title} className="flex flex-col gap-7">
      <div className="flex flex-col gap-3">
        <div className="flex flex-wrap items-end justify-between gap-x-6 gap-y-3">
          <div className="flex flex-col gap-2">
            <SectionLabel>{confirmed ? WORDS.suggested : WORDS.billedCode}</SectionLabel>
            <p className="m-0 font-display text-display-lg leading-none font-semibold tracking-tightest tabular-nums">{shown ?? FORMAT_WORDS.empty}</p>
          </div>
          <Figures em={em} confirmed={confirmed} />
        </div>
        <p className="m-0 flex flex-wrap items-center gap-x-2 gap-y-1 text-body-lg">
          <ToneDot tone={status.tone} />
          <span className="font-medium">{status.label}</span>
          {summary ? <span className="text-secondary">· {summary}</span> : null}
        </p>
      </div>
      {ladder ? <HeroLadder ladder={ladder} em={em} suggested={confirmed ? em.code_after : null} tone={status.tone} /> : null}
      {ladder && meters.length > 0 ? <LevelMeters rows={meters} steps={ladder.mdm_steps} /> : null}
    </section>
  );
}
