import type { CSSProperties } from "react";
import type { StatusTone } from "@/components/ui/StatusDot";
import type { VisitLadder } from "@/lib/api/types";
import { REVIEW_TEXT } from "../strings";
import { SectionLabel } from "./SectionLabel";
import styles from "./review.module.css";

const WORDS = REVIEW_TEXT.hero;

const RINGS: Record<StatusTone, string> = {
  ok: "border-ok ring-ok",
  warn: "border-warn ring-warn",
  bad: "border-bad ring-bad",
  low: "border-low ring-low",
  dark: "border-inverse ring-inverse",
  neutral: "border-neutral ring-neutral",
};

const WORDINGS: Record<StatusTone, string> = {
  ok: "text-ok-text",
  warn: "text-warn-text",
  bad: "text-bad-text",
  low: "text-label",
  dark: "text-label",
  neutral: "text-secondary",
};

const HALO = "shadow-[0_0_0_5px_color-mix(in_srgb,var(--color-shade)_8%,transparent)]";

interface LevelLadderProps {
  ladder: VisitLadder;
  billed: string | null;
  suggested: string | null;
  tone: StatusTone;
}

interface RungProps {
  code: string;
  billed: boolean;
  suggested: boolean;
  tone: StatusTone;
}

function Rung({ code, billed, suggested, tone }: RungProps) {
  const role = billed && suggested ? WORDS.roles.both : suggested ? WORDS.roles.suggested : billed ? WORDS.roles.billed : null;
  let dot = "size-3 rounded-full bg-separator";
  if (suggested) dot = `size-5 rounded-full bg-inverse ${HALO} ${billed ? `ring-2 ring-offset-2 ring-offset-surface ${RINGS[tone]}` : ""}`;
  else if (billed) dot = `size-5 rounded-full border-2 bg-surface ${RINGS[tone]}`;
  const words = suggested ? "font-semibold text-label" : billed ? WORDINGS[tone] : "text-secondary";
  return (
    <li className="flex min-w-0 flex-col items-center gap-2 px-0.5 text-center">
      <span className="flex h-5 items-center justify-center" aria-hidden="true">
        <span className={dot} />
      </span>
      <span className={`flex flex-col leading-tight ${words}`}>
        <span className="text-subhead tabular-nums">{code}</span>
        {role ? <span className="text-caption break-words">{role}</span> : null}
      </span>
    </li>
  );
}

function span(codes: string[], billed: string | null, suggested: string | null): CSSProperties | null {
  const from = billed ? codes.indexOf(billed) : -1;
  const to = suggested ? codes.indexOf(suggested) : -1;
  if (from < 0 || to < 0 || from === to) return null;
  return { left: `${((Math.min(from, to) + 0.5) / codes.length) * 100}%`, width: `${(Math.abs(from - to) / codes.length) * 100}%` };
}

export function LevelLadder({ ladder, billed, suggested, tone }: LevelLadderProps) {
  const codes = ladder.levels.map((level) => level.code);
  const edge = `${50 / codes.length}%`;
  const between = span(codes, billed, suggested);
  return (
    <div className="flex flex-col gap-3.5">
      <SectionLabel>{ladder.family}</SectionLabel>
      <div className="relative">
        <span aria-hidden="true" className="absolute top-2.25 h-0.5 rounded-full bg-separator" style={{ left: edge, right: edge }} />
        {between ? <span aria-hidden="true" className={`absolute top-2.25 h-0.5 rounded-full bg-inverse ${styles.grow}`} style={between} /> : null}
        <ol
          aria-label={WORDS.ladderLabel(ladder.family)}
          className="relative m-0 grid list-none p-0"
          style={{ gridTemplateColumns: `repeat(${codes.length}, minmax(0, 1fr))` }}
        >
          {codes.map((code) => (
            <Rung key={code} code={code} billed={code === billed} suggested={code === suggested} tone={tone} />
          ))}
        </ol>
      </div>
    </div>
  );
}
