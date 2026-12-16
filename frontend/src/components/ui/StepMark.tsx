import { CheckMark } from "./CheckMark";

export type StepState = "complete" | "incomplete" | "attention";

export function StepMark({ state, label }: { state: StepState; label: string }) {
  if (state === "complete") {
    return (
      <span className="flex size-4.5 flex-none items-center justify-center rounded-full bg-ok">
        <CheckMark size={10} className="text-white" />
        <span className="sr-only">{label}</span>
      </span>
    );
  }
  if (state === "attention") {
    return (
      <span className="flex size-4.5 flex-none items-center justify-center rounded-full bg-warn text-caption font-bold text-white">
        <span aria-hidden="true">!</span>
        <span className="sr-only">{label}</span>
      </span>
    );
  }
  return (
    <span className="m-px size-4 flex-none rounded-full shadow-option">
      <span className="sr-only">{label}</span>
    </span>
  );
}
