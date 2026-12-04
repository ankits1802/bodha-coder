"use client";

import { useId, useState } from "react";
import { Chevron } from "@/components/ui/Chevron";
import { StatusDot } from "@/components/ui/StatusDot";
import type { ProviderMonthRow } from "@/lib/api/types";
import { formatCount } from "@/lib/format";
import { COMPLIANCE_TEXT } from "../strings";
import { FlaggedNoteList } from "./FlaggedNoteList";

const words = COMPLIANCE_TEXT.flaggedProviders;

export function FlaggedProviderItem({ row, month }: { row: ProviderMonthRow; month: string }) {
  const [open, setOpen] = useState(false);
  const listId = useId();
  const facts = [
    words.visits(row.notes, formatCount(row.notes)),
    words.billedTooHigh(formatCount(row.billed_too_high)),
    words.billedTooLow(formatCount(row.billed_too_low)),
    words.highRisk(formatCount(row.high_risk)),
  ];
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
          <span className="text-subhead text-secondary">{facts.join(" · ")}</span>
        </span>
        <StatusDot tone="bad">{words.flagged(formatCount(row.flagged))}</StatusDot>
        <Chevron direction={open ? "down" : "right"} />
      </button>
      <div id={listId} hidden={!open}>
        {open ? <FlaggedNoteList providerId={row.provider_id} providerName={row.provider_name} month={month} /> : null}
      </div>
    </li>
  );
}
