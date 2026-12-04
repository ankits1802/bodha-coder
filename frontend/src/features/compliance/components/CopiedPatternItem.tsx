"use client";

import { useId, useState } from "react";
import { Chevron } from "@/components/ui/Chevron";
import type { CopiedPattern } from "@/lib/api/types";
import { patternFacts } from "../copiedText";
import { COMPLIANCE_TEXT } from "../strings";
import { CopiedPatternDetail } from "./CopiedPatternDetail";

const words = COMPLIANCE_TEXT.copiedText;

interface CopiedPatternItemProps {
  pattern: CopiedPattern;
  providerId: string;
}

export function CopiedPatternItem({ pattern, providerId }: CopiedPatternItemProps) {
  const [open, setOpen] = useState(false);
  const detailId = useId();
  return (
    <li>
      <button
        type="button"
        aria-expanded={open}
        aria-controls={detailId}
        onClick={() => setOpen(!open)}
        className="flex w-full flex-wrap items-center gap-x-4 gap-y-1.5 py-3 pr-4.5 pl-8 text-left hover:bg-row-hover"
      >
        <span className="flex min-w-0 flex-1 basis-56 flex-col gap-0.5">
          <span className="font-semibold">{words.sections[pattern.section]}</span>
          <span className="text-subhead text-secondary">{patternFacts(pattern).join(" · ")}</span>
        </span>
        <Chevron direction={open ? "down" : "right"} />
      </button>
      <div id={detailId} hidden={!open}>
        {open ? <CopiedPatternDetail clusterId={pattern.cluster_id} providerId={providerId} /> : null}
      </div>
    </li>
  );
}
