"use client";

import { useId } from "react";
import { Chevron } from "@/components/ui/Chevron";
import { ToneDot } from "@/components/ui/StatusDot";
import type { SameVisitNote } from "@/lib/api/types";
import type { ReviewCategory } from "../reviewList";
import type { Blocker } from "../reviewTabs";
import { REVIEW_TEXT } from "../strings";
import { SameVisitItem } from "./SameVisitItem";

const PLACES: Record<ReviewCategory, string> = {
  changes: REVIEW_TEXT.details.changes,
  hcc: REVIEW_TEXT.details.hccPlace,
  audit: REVIEW_TEXT.tabs.audit,
  questions: REVIEW_TEXT.tabs.fix,
};

interface DecisionNeededProps {
  items: Blocker[];
  onOpen: (item: Blocker) => void;
  visits?: SameVisitNote[];
  onSeparate?: ((visit: SameVisitNote) => void) | null;
}

export function DecisionNeeded({ items, onOpen, visits = [], onSeparate = null }: DecisionNeededProps) {
  const headingId = useId();
  if (items.length === 0 && visits.length === 0) return null;
  return (
    <section aria-labelledby={headingId} className="flex flex-col gap-1 rounded-panel border border-hairline px-4 pt-3.5 pb-2.5">
      <h3 id={headingId} className="m-0 flex items-center gap-1.75 px-1 font-sans text-subhead font-semibold">
        <ToneDot tone="warn" />
        {REVIEW_TEXT.blockers.title}
      </h3>
      <ul className="m-0 list-none p-0">
        {visits.map((visit) => (
          <SameVisitItem key={visit.note_id} visit={visit} onSeparate={onSeparate} />
        ))}
        {items.map((item) => (
          <li key={item.key}>
            <button
              type="button"
              onClick={() => onOpen(item)}
              className="flex min-h-9 w-full cursor-pointer items-center gap-1.5 rounded-control border-0 bg-transparent px-1 text-left text-body text-label transition-colors hover:bg-row-hover focus-visible:outline-offset-[-2px]"
            >
              <span className="min-w-0 truncate">{item.title}</span>{" "}
              <span className="flex-none text-subhead text-secondary">· {PLACES[item.category]}</span>
              <Chevron className="ml-auto flex-none text-tertiary" />
            </button>
          </li>
        ))}
      </ul>
    </section>
  );
}
