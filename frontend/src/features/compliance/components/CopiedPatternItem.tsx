"use client";

import { useId, useState } from "react";
import { FoldButton } from "@/components/ui/FoldButton";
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
      <FoldButton open={open} controls={detailId} onToggle={() => setOpen(!open)} className="py-3 pr-inset pl-8">
        <span className="flex min-w-0 flex-1 basis-56 flex-col gap-0.5">
          <span className="font-semibold">{words.sections[pattern.section]}</span>
          <span className="text-subhead text-secondary">{patternFacts(pattern).join(" · ")}</span>
        </span>
      </FoldButton>
      <div id={detailId} hidden={!open}>
        {open ? <CopiedPatternDetail clusterId={pattern.cluster_id} providerId={providerId} /> : null}
      </div>
    </li>
  );
}
