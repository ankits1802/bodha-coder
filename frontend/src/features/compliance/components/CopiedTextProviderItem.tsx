"use client";

import { useId, useState } from "react";
import { Chevron } from "@/components/ui/Chevron";
import { StatusDot } from "@/components/ui/StatusDot";
import type { CopiedTextProvider } from "@/lib/api/types";
import { patternCount, providerFacts } from "../copiedText";
import { COMPLIANCE_TEXT } from "../strings";
import { CopiedPatternItem } from "./CopiedPatternItem";

const words = COMPLIANCE_TEXT.copiedText;

export function CopiedTextProviderItem({ row }: { row: CopiedTextProvider }) {
  const [open, setOpen] = useState(false);
  const listId = useId();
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
          <span className="text-subhead text-secondary">{providerFacts(row).join(" · ")}</span>
        </span>
        <StatusDot tone="warn">{patternCount(row)}</StatusDot>
        <Chevron direction={open ? "down" : "right"} />
      </button>
      <div id={listId} hidden={!open}>
        {open ? (
          <ul aria-label={words.patternsLabel(row.provider_name)} className="m-0 list-none divide-y divide-hairline border-t border-hairline p-0">
            {row.patterns.map((pattern) => (
              <CopiedPatternItem key={pattern.cluster_id} pattern={pattern} providerId={row.provider_id} />
            ))}
          </ul>
        ) : null}
      </div>
    </li>
  );
}
