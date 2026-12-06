"use client";

import { useId, useState } from "react";
import { Chevron } from "@/components/ui/Chevron";
import { StatusDot } from "@/components/ui/StatusDot";
import type { CopiedTextProvider } from "@/lib/api/types";
import { outsideAiCount, patternCount, providerFacts } from "../copiedText";
import { COMPLIANCE_TEXT } from "../strings";
import { CopiedNoteRow } from "./CopiedNoteRow";
import { CopiedPatternItem } from "./CopiedPatternItem";

const words = COMPLIANCE_TEXT.copiedText;
const LIST = "m-0 list-none divide-y divide-hairline border-t border-hairline";

function ProviderLists({ row }: { row: CopiedTextProvider }) {
  return (
    <>
      {row.patterns.length > 0 ? (
        <ul aria-label={words.patternsLabel(row.provider_name)} className={`${LIST} p-0`}>
          {row.patterns.map((pattern) => (
            <CopiedPatternItem key={pattern.cluster_id} pattern={pattern} providerId={row.provider_id} />
          ))}
        </ul>
      ) : null}
      {row.outside_ai_notes.length > 0 ? (
        <ul aria-label={words.outsideAiLabel(row.provider_name)} className={`${LIST} py-0 pr-4.5 pl-8`}>
          {row.outside_ai_notes.map((note) => (
            <CopiedNoteRow key={note.id} note={note} />
          ))}
        </ul>
      ) : null}
    </>
  );
}

export function CopiedTextProviderItem({ row }: { row: CopiedTextProvider }) {
  const [open, setOpen] = useState(false);
  const listId = useId();
  const facts = providerFacts(row);
  return (
    <li>
      <button
        type="button"
        aria-expanded={open}
        aria-controls={listId}
        onClick={() => setOpen(!open)}
        className="flex w-full flex-wrap items-center gap-x-4 gap-y-1.5 px-4.5 py-3.5 text-left hover:bg-row-hover"
      >
        <span className="flex min-w-0 flex-1 basis-48 flex-col gap-0.5">
          <span className="truncate text-body-lg font-semibold">{row.provider_name}</span>
          {facts.length > 0 ? <span className="text-subhead text-secondary">{facts.join(" · ")}</span> : null}
        </span>
        {row.patterns.length > 0 ? <StatusDot tone="warn">{patternCount(row)}</StatusDot> : null}
        {row.outside_ai_notes.length > 0 ? <StatusDot tone="warn">{outsideAiCount(row)}</StatusDot> : null}
        <Chevron direction={open ? "down" : "right"} />
      </button>
      <div id={listId} hidden={!open}>
        {open ? <ProviderLists row={row} /> : null}
      </div>
    </li>
  );
}
