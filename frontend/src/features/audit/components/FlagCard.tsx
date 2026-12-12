"use client";

import { useId, useState, type ReactNode } from "react";
import { Chevron } from "@/components/ui/Chevron";
import { StatusDot, type StatusTone } from "@/components/ui/StatusDot";

interface FlagCardProps {
  title: string;
  tone: StatusTone;
  value: string;
  facts: string;
  children: ReactNode | null;
}

const EASE = "duration-300 ease-[cubic-bezier(0.2,0.8,0.2,1)] motion-reduce:transition-none";

function Summary({ title, tone, value, facts }: Omit<FlagCardProps, "children">) {
  return (
    <span className="flex min-w-0 flex-1 flex-col gap-1.5">
      <StatusDot tone={tone} className="font-semibold text-label">
        {title}
      </StatusDot>{" "}
      <span className="text-stat font-semibold tracking-title tabular-nums">{value}</span>{" "}
      <span className="text-subhead text-secondary">{facts}</span>
    </span>
  );
}

export function FlagCard({ children, ...summary }: FlagCardProps) {
  const [open, setOpen] = useState(false);
  const panelId = useId();
  if (children === null) {
    return (
      <div className="flex rounded-panel bg-surface px-5 py-4.5 shadow-panel">
        <Summary {...summary} />
      </div>
    );
  }
  return (
    <div className="flex flex-col rounded-panel bg-surface shadow-panel">
      <h3 className="m-0 font-sans text-[length:inherit] font-normal">
        <button
          type="button"
          aria-expanded={open}
          aria-controls={panelId}
          onClick={() => setOpen(!open)}
          className="flex w-full cursor-pointer items-center gap-4 rounded-panel border-0 bg-transparent px-5 py-4.5 text-left text-label transition-colors hover:bg-row-hover focus-visible:outline-offset-[-2px]"
        >
          <Summary {...summary} />
          <Chevron direction="down" className={`flex-none text-tertiary transition-transform ${EASE} ${open ? "rotate-180" : ""}`} />
        </button>
      </h3>
      <div id={panelId} inert={!open} hidden={!open} className="border-t border-separator px-5 pt-1 pb-3">
        {open ? children : null}
      </div>
    </div>
  );
}
