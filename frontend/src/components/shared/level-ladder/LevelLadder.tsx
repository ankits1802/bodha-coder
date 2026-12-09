import type { CSSProperties } from "react";
import type { StatusTone } from "@/components/ui/StatusDot";
import styles from "./ladder.module.css";

export interface LadderNames {
  suggested: string;
  billed: string;
  both: string;
}

interface LevelLadderProps {
  label: string;
  codes: string[];
  billed: string | null;
  suggested: string | null;
  tone: StatusTone;
  names: LadderNames;
}

interface RungProps {
  code: string;
  billed: boolean;
  suggested: boolean;
  tone: StatusTone;
  names: LadderNames;
}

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

function roleName({ billed, suggested, names }: Pick<RungProps, "billed" | "suggested" | "names">): string | null {
  if (billed && suggested) return names.both;
  if (suggested) return names.suggested;
  return billed ? names.billed : null;
}

function dotClass({ billed, suggested, tone }: Pick<RungProps, "billed" | "suggested" | "tone">): string {
  if (suggested) return `size-5 rounded-full bg-inverse ${HALO} ${billed ? `ring-2 ring-offset-2 ring-offset-surface ${RINGS[tone]}` : ""}`;
  return billed ? `size-5 rounded-full border-2 bg-surface ${RINGS[tone]}` : "size-3 rounded-full bg-separator";
}

function Rung(props: RungProps) {
  const role = roleName(props);
  const words = props.suggested ? "font-semibold text-label" : props.billed ? WORDINGS[props.tone] : "text-secondary";
  return (
    <li className="flex min-w-0 flex-col items-center gap-2 px-0.5 text-center">
      <span className="flex h-5 items-center justify-center" aria-hidden="true">
        <span className={dotClass(props)} />
      </span>
      <span className="flex flex-col leading-tight">
        <span className={`text-subhead tabular-nums ${words}`}>{props.code}</span>
        {role ? <span className={`text-caption break-words ${words}`}>{role}</span> : null}
      </span>
    </li>
  );
}

export function ladderSpan(codes: string[], billed: string | null, suggested: string | null): CSSProperties | null {
  const from = billed ? codes.indexOf(billed) : -1;
  const to = suggested ? codes.indexOf(suggested) : -1;
  if (from < 0 || to < 0 || from === to) return null;
  return { left: `${((Math.min(from, to) + 0.5) / codes.length) * 100}%`, width: `${(Math.abs(from - to) / codes.length) * 100}%` };
}

export function LevelLadder({ label, codes, billed, suggested, tone, names }: LevelLadderProps) {
  const edge = `${50 / codes.length}%`;
  const between = ladderSpan(codes, billed, suggested);
  return (
    <div className="relative">
      <span aria-hidden="true" className="absolute top-2.25 h-0.5 rounded-full bg-separator" style={{ left: edge, right: edge }} />
      {between ? <span aria-hidden="true" className={`absolute top-2.25 h-0.5 rounded-full bg-inverse ${styles.grow}`} style={between} /> : null}
      <ol aria-label={label} className="relative m-0 grid list-none p-0" style={{ gridTemplateColumns: `repeat(${codes.length}, minmax(0, 1fr))` }}>
        {codes.map((code) => (
          <Rung key={code} code={code} billed={code === billed} suggested={code === suggested} tone={tone} names={names} />
        ))}
      </ol>
    </div>
  );
}
