"use client";

import { useRef } from "react";
import { Button } from "@/components/ui/Button";
import { StatusDot } from "@/components/ui/StatusDot";
import { useAction } from "@/hooks/useAction";
import { importCoderLevels } from "@/lib/api/audits";
import type { CoderImport as CoderImportResult } from "@/lib/api/types";
import { AUDIT_TEXT } from "../strings";

const CSV_ACCEPT = ".csv,text/csv";

interface CoderImportProps {
  projectId: string;
  onImported: (result: CoderImportResult) => void;
}

export function CoderImport({ projectId, onImported }: CoderImportProps) {
  const input = useRef<HTMLInputElement>(null);
  const action = useAction(importCoderLevels);

  async function chosen(file: File | undefined): Promise<void> {
    if (!file) return;
    const outcome = await action.run(projectId, file);
    if (outcome.ok) onImported(outcome.value);
  }

  return (
    <span className="inline-flex flex-wrap items-center gap-2">
      <input
        ref={input}
        type="file"
        accept={CSV_ACCEPT}
        tabIndex={-1}
        aria-hidden="true"
        className="hidden"
        onChange={(event) => {
          void chosen(event.target.files?.[0]);
          event.target.value = "";
        }}
      />
      <Button onClick={() => input.current?.click()} pending={action.pending}>
        {AUDIT_TEXT.coder.import}
      </Button>
      {action.error ? (
        <span role="alert">
          <StatusDot tone="bad">{action.error}</StatusDot>
        </span>
      ) : null}
    </span>
  );
}
