import { useId } from "react";
import { CheckMark } from "@/components/ui/CheckMark";
import { CrossMark } from "@/components/ui/CrossMark";
import { SCORE_MAX } from "../auditView";
import type { Necessity } from "../cdiView";
import { REVIEW_TEXT } from "../strings";
import { MajorHeading } from "./MajorHeading";

const WORDS = REVIEW_TEXT.cdi;

function Verdict({ necessity }: { necessity: Necessity }) {
  const tint = necessity.met ? "bg-highlight-ok text-ok-text" : "bg-highlight-bad text-bad-text";
  return (
    <span aria-hidden="true" className={`flex size-11 flex-none items-center justify-center rounded-full ${tint}`}>
      {necessity.met ? <CheckMark size={22} /> : <CrossMark size={18} />}
    </span>
  );
}

function Score({ score }: { score: number }) {
  return (
    <p className="m-0 ml-auto flex flex-col items-end gap-0.5">
      <span className="text-body font-semibold text-secondary">{WORDS.score}</span>
      <span className="font-display text-mega leading-[0.95] font-semibold tracking-tightest tabular-nums">{score}</span>
      <span className="text-subhead text-secondary">{WORDS.scoreOf(SCORE_MAX)}</span>
    </p>
  );
}

export function NecessityHero({ necessity, score }: { necessity: Necessity | null; score: number | null }) {
  const headingId = useId();
  return (
    <div className="flex flex-wrap items-start justify-between gap-6">
      {necessity ? (
        <section aria-labelledby={headingId} className="flex min-w-0 flex-[1_1_22rem] flex-col gap-2.5">
          <MajorHeading id={headingId}>{WORDS.necessity}</MajorHeading>
          <div className="flex items-center gap-3.5">
            <Verdict necessity={necessity} />
            <p className="m-0 font-display text-large-title leading-none font-semibold tracking-headline">{necessity.met ? WORDS.met : WORDS.notMet}</p>
          </div>
          {necessity.note ? <p className="m-0 text-body-lg text-secondary">{necessity.note}</p> : null}
        </section>
      ) : null}
      {score !== null ? <Score score={score} /> : null}
    </div>
  );
}
