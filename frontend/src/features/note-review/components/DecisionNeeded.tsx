"use client";

import { useId, type ReactNode } from "react";
import { ruleTitle } from "@/components/shared/project-rules/ruleWords";
import { Chevron } from "@/components/ui/Chevron";
import { StatusDot, ToneDot } from "@/components/ui/StatusDot";
import type { NoteRule, SameVisitNote } from "@/lib/api/types";
import type { Blocker, BlockerPlace } from "../reviewTabs";
import { REVIEW_TEXT } from "../strings";
import { SameVisitItem } from "./SameVisitItem";

const PLACES: Record<BlockerPlace, string> = REVIEW_TEXT.blockers.places;

interface DecisionNeededProps {
  items: Blocker[];
  onOpen: (item: Blocker) => void;
  visits?: SameVisitNote[];
  onSeparate?: ((visit: SameVisitNote) => void) | null;
  flags?: NoteRule[];
  onFlag?: () => void;
}

function DecisionRow({ onClick, children }: { onClick: () => void; children: ReactNode }) {
  return (
    <li>
      <button
        type="button"
        onClick={onClick}
        className="flex min-h-9 w-full cursor-pointer items-center gap-1.5 rounded-control border-0 bg-transparent px-1 text-left text-body text-label transition-colors hover:bg-row-hover focus-visible:outline-offset-[-2px]"
      >
        {children}
        <Chevron className="ml-auto flex-none text-tertiary" />
      </button>
    </li>
  );
}

export function DecisionNeeded({ items, onOpen, visits = [], onSeparate = null, flags = [], onFlag = () => undefined }: DecisionNeededProps) {
  const headingId = useId();
  if (items.length === 0 && visits.length === 0 && flags.length === 0) return null;
  return (
    <section aria-labelledby={headingId} className="flex flex-col gap-1 rounded-panel border border-hairline px-4 pt-3.5 pb-2.5">
      <h2 id={headingId} className="m-0 flex items-center gap-1.75 px-1 font-sans text-subhead font-semibold">
        <ToneDot tone="warn" />
        {REVIEW_TEXT.blockers.title}
      </h2>
      <ul className="m-0 list-none p-0">
        {visits.map((visit) => (
          <SameVisitItem key={visit.note_id} visit={visit} onSeparate={onSeparate} />
        ))}
        {items.map((item) => (
          <DecisionRow key={item.key} onClick={() => onOpen(item)}>
            <span className="min-w-0 truncate">{item.title}</span>{" "}
            <span className="flex-none text-subhead text-secondary">· {PLACES[item.place]}</span>
          </DecisionRow>
        ))}
        {flags.map((rule) => (
          <DecisionRow key={rule.id} onClick={onFlag}>
            <span className="min-w-0 truncate">{ruleTitle(rule)}</span>{" "}
            <StatusDot tone="bad" className="flex-none">
              {REVIEW_TEXT.rules.status.flagged}
            </StatusDot>
          </DecisionRow>
        ))}
      </ul>
    </section>
  );
}
