import { useId } from "react";
import { CheckMark } from "@/components/ui/CheckMark";
import { CrossMark } from "@/components/ui/CrossMark";
import type { Necessity } from "../cdiView";
import { REVIEW_TEXT } from "../strings";
import { SectionLabel } from "./SectionLabel";

const WORDS = REVIEW_TEXT.cdi;

function Verdict({ necessity }: { necessity: Necessity }) {
  const tint = necessity.met ? "bg-highlight-ok text-ok-text" : "bg-highlight-bad text-bad-text";
  return (
    <span aria-hidden="true" className={`flex size-13 flex-none items-center justify-center rounded-full ${tint}`}>
      {necessity.met ? <CheckMark size={26} /> : <CrossMark size={22} />}
    </span>
  );
}

function Score({ score }: { score: number }) {
  return (
    <p className="m-0 flex flex-col gap-0.5">
      <span className="text-caption text-secondary">{WORDS.score}</span>
      <span className="text-title2 font-semibold tracking-headline tabular-nums">{score}</span>
    </p>
  );
}

export function NecessityHero({ necessity, score }: { necessity: Necessity | null; score: number | null }) {
  const headingId = useId();
  if (!necessity) return score !== null ? <Score score={score} /> : null;
  return (
    <section aria-labelledby={headingId} className="flex flex-wrap items-center justify-between gap-x-8 gap-y-4">
      <div className="flex min-w-0 items-center gap-4">
        <Verdict necessity={necessity} />
        <div className="flex min-w-0 flex-col gap-1">
          <SectionLabel id={headingId}>{WORDS.necessity}</SectionLabel>
          <p className="m-0 font-display text-display leading-none font-semibold tracking-display">{necessity.met ? WORDS.met : WORDS.notMet}</p>
          {necessity.note ? <p className="m-0 mt-1 text-body-lg text-secondary">{necessity.note}</p> : null}
        </div>
      </div>
      {score !== null ? <Score score={score} /> : null}
    </section>
  );
}
