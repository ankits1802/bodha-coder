import type { ReactNode } from "react";
import { FoldChevron } from "./Chevron";
import { spaced } from "./spaced";

interface FoldButtonProps {
  open: boolean;
  controls?: string;
  onToggle: () => void;
  className?: string;
  children: ReactNode;
}

interface FoldIconButtonProps {
  open: boolean;
  label: string;
  controls?: string;
  onToggle: () => void;
}

export function FoldButton({ open, controls, onToggle, className = "px-inset py-3.5", children }: FoldButtonProps) {
  return (
    <button
      type="button"
      aria-expanded={open}
      aria-controls={controls}
      onClick={onToggle}
      className={`flex w-full cursor-pointer items-center gap-4 border-0 bg-transparent text-left text-label hover:bg-row-hover focus-visible:-outline-offset-2 ${className}`}
    >
      <span className="flex min-w-0 flex-1 flex-wrap items-center gap-x-4 gap-y-1.5">{spaced(children)}</span>
      <FoldChevron open={open} />
    </button>
  );
}

export function FoldIconButton({ open, label, controls, onToggle }: FoldIconButtonProps) {
  return (
    <button
      type="button"
      aria-expanded={open}
      aria-controls={controls}
      aria-label={label}
      onClick={onToggle}
      className="inline-flex size-8 cursor-pointer items-center justify-center rounded-control border-0 bg-transparent text-tertiary hover:bg-row-hover"
    >
      <FoldChevron open={open} />
    </button>
  );
}
