"use client";

import { useId, type ReactNode } from "react";
import { FoldButton } from "./FoldButton";

interface FoldSectionProps {
  title: string;
  facts: string;
  open: boolean;
  onToggle: () => void;
  actions?: ReactNode;
  level?: "h2" | "h3";
  children: ReactNode;
}

export function FoldSection({ title, facts, open, onToggle, actions, level: Heading = "h2", children }: FoldSectionProps) {
  const bodyId = useId();
  return (
    <div className="w-full border-t border-hairline first:border-t-0">
      <div className={`flex flex-wrap items-center gap-x-2 bg-group-row pr-3 ${open ? "border-b border-hairline" : ""}`}>
        <Heading className="m-0 min-w-0 flex-1 basis-72 text-body font-normal">
          <FoldButton open={open} controls={open ? bodyId : undefined} onToggle={onToggle} className="px-4 py-3.5">
            <span className="text-headline font-semibold">{title}</span>
            <span className="text-subhead text-secondary tabular-nums">{facts}</span>
          </FoldButton>
        </Heading>
        {actions ? <div className="flex items-center gap-1.5 py-2 pl-4">{actions}</div> : null}
      </div>
      {open ? <div id={bodyId}>{children}</div> : null}
    </div>
  );
}
