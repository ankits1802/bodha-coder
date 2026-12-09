import type { LevelChangeView } from "@/lib/api/types";
import { RESPOND_TEXT } from "./strings";

type StepRole = "supported" | "billed" | "other";

const WORDS = RESPOND_TEXT.ladder;

const BILLED_TONE = {
  lower: { ring: "border-bad-text", text: "text-bad-text" },
  raise: { ring: "border-warn-text", text: "text-warn-text" },
} as const;

function roleOf(code: string, change: LevelChangeView): StepRole {
  if (code === change.approved) return "supported";
  return code === change.billed ? "billed" : "other";
}

function Marker({ role, ring }: { role: StepRole; ring: string }) {
  if (role === "supported") return <span className="size-5 rounded-full bg-inverse" />;
  if (role === "billed") return <span className={`size-5 rounded-full border-2 bg-surface ${ring}`} />;
  return <span className="size-3 rounded-full bg-separator" />;
}

function stepPercent(index: number, count: number): string {
  return `${((index + 0.5) * 100) / count}%`;
}

export function LevelLadder({ change }: { change: LevelChangeView }) {
  const { steps } = change;
  const supported = change.approved ? steps.indexOf(change.approved) : -1;
  const billed = change.billed ? steps.indexOf(change.billed) : -1;
  if (supported < 0 || billed < 0) return null;
  const tone = BILLED_TONE[change.direction];
  const span = { left: stepPercent(Math.min(supported, billed), steps.length), width: `${(Math.abs(billed - supported) * 100) / steps.length}%` };

  return (
    <div className="relative">
      <span aria-hidden="true" className="absolute top-2.25 h-0.5 bg-separator" style={{ left: stepPercent(0, steps.length), right: stepPercent(0, steps.length) }} />
      <span aria-hidden="true" className="absolute top-2.25 h-0.5 bg-inverse" style={span} />
      <ol aria-label={WORDS.label} className="relative m-0 grid list-none p-0" style={{ gridTemplateColumns: `repeat(${steps.length}, minmax(0, 1fr))` }}>
        {steps.map((code) => {
          const role = roleOf(code, change);
          return (
            <li key={code} className="flex flex-col items-center gap-1.5 text-center">
              <span className="flex h-5 items-center">
                <Marker role={role} ring={tone.ring} />
              </span>
              <span className={`text-subhead tabular-nums ${role === "other" ? "text-secondary" : "font-semibold"} ${role === "billed" ? tone.text : ""}`}>
                {code}
              </span>
              {role === "other" ? null : (
                <span className={`text-footnote ${role === "billed" ? tone.text : "text-secondary"}`}>
                  {role === "supported" ? WORDS.supported : WORDS.billed}
                </span>
              )}
            </li>
          );
        })}
      </ol>
    </div>
  );
}
