import { REVIEW_TEXT } from "../strings";
import type { LevelRow } from "../visitLevel";
import styles from "./review.module.css";

const WORDS = REVIEW_TEXT.hero;

function stepOf(steps: string[], value: string | number | null): number {
  return typeof value === "string" ? steps.indexOf(value) : -1;
}

export function meterText(row: Pick<LevelRow, "shown" | "needed" | "met">): string {
  const shown = typeof row.shown === "string" ? row.shown : WORDS.meterNone;
  if (row.met === false && typeof row.needed === "string") return WORDS.meterShort(shown, row.needed);
  return row.met === true ? WORDS.meterMet(shown) : shown;
}

type StepState = "filled" | "needed" | "empty";

const STEP_CLASSES: Record<StepState, string> = {
  filled: `bg-inverse ${styles.fill}`,
  needed: "relative bg-[color-mix(in_srgb,var(--color-bad)_32%,transparent)]",
  empty: "bg-fill",
};

export function stepState(index: number, shown: number, needed: number): StepState {
  if (index <= shown) return "filled";
  return index === needed ? "needed" : "empty";
}

function Step({ state }: { state: StepState }) {
  return (
    <span data-step={state} className={`h-1.5 rounded-full ${STEP_CLASSES[state]}`}>
      {state === "needed" ? <span className="absolute -inset-y-1 right-0 w-0.5 rounded-full bg-bad" /> : null}
    </span>
  );
}

function Meter({ row, steps }: { row: LevelRow; steps: string[] }) {
  const shown = stepOf(steps, row.shown);
  const needed = stepOf(steps, row.needed);
  return (
    <div className="col-span-full grid grid-cols-subgrid items-center gap-y-1.5">
      <dt className="col-span-2 text-body font-medium @md:col-span-1">{REVIEW_TEXT.level.elements[row.element]}</dt>
      <dd aria-hidden="true" className="m-0 grid gap-1" style={{ gridTemplateColumns: `repeat(${steps.length}, minmax(0, 1fr))` }}>
        {steps.map((step, index) => (
          <Step key={step} state={stepState(index, shown, needed)} />
        ))}
      </dd>
      <dd className="m-0 text-subhead whitespace-nowrap text-secondary">{meterText(row)}</dd>
    </div>
  );
}

export function LevelMeters({ rows, steps }: { rows: LevelRow[]; steps: string[] }) {
  return (
    <div className="@container">
      <dl className="m-0 grid grid-cols-[minmax(0,1fr)_auto] gap-x-4 gap-y-4 @md:grid-cols-[minmax(0,1.3fr)_minmax(0,1fr)_auto] @md:gap-x-5">
        {rows.map((row) => (
          <Meter key={row.element} row={row} steps={steps} />
        ))}
      </dl>
    </div>
  );
}
