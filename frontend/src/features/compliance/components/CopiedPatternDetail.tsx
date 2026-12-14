"use client";

import { useState } from "react";
import { Button } from "@/components/ui/Button";
import { RemoteView } from "@/components/ui/RemoteView";
import { StatusDot } from "@/components/ui/StatusDot";
import { useAction } from "@/hooks/useAction";
import { useRemote } from "@/hooks/useRemote";
import { approveCopiedTemplate, getCopiedPattern } from "@/lib/api/defensibility";
import type { CopiedPatternDetail as PatternDetail } from "@/lib/api/types";
import { COMPLIANCE_TEXT } from "../strings";
import { CopiedNoteRow } from "./CopiedNoteRow";

const words = COMPLIANCE_TEXT.copiedText;
const REMOTE_TEXT = { loading: words.detailLoading, empty: words.detailEmpty, retry: words.retry };

function PatternBody({ detail }: { detail: PatternDetail }) {
  const approve = useAction(approveCopiedTemplate);
  const [approved, setApproved] = useState(detail.approved);
  async function mark(): Promise<void> {
    const outcome = await approve.run(detail.cluster_id);
    if (outcome.ok) setApproved(true);
  }
  return (
    <div className="flex flex-col gap-3 border-t border-hairline py-3.5 pr-inset pl-8">
      <figure className="m-0 rounded-field bg-muted-panel px-3.5 py-2.5">
        <figcaption className="text-caption text-secondary">{words.passage}</figcaption>
        <p className="m-0 whitespace-pre-wrap break-words">{detail.passage}</p>
      </figure>
      <ul aria-label={words.notesLabel} className="m-0 list-none divide-y divide-hairline p-0">
        {detail.notes.map((note) => (
          <CopiedNoteRow key={note.id} note={note} />
        ))}
      </ul>
      <div className="flex flex-wrap items-center gap-3">
        {approved ? (
          <StatusDot tone="ok">{words.approved}</StatusDot>
        ) : (
          <Button size="sm" pending={approve.pending} onClick={() => void mark()}>
            {words.approve}
          </Button>
        )}
        {approve.error ? (
          <span role="alert" className="text-footnote text-bad-text">
            {approve.error}
          </span>
        ) : null}
      </div>
    </div>
  );
}

interface CopiedPatternDetailProps {
  clusterId: number;
  providerId: string;
}

export function CopiedPatternDetail({ clusterId, providerId }: CopiedPatternDetailProps) {
  const detail = useRemote(`copied-pattern:${clusterId}:${providerId}`, () => getCopiedPattern(clusterId, providerId));
  return (
    <RemoteView state={detail.state} text={REMOTE_TEXT} onRetry={detail.reload}>
      {(data) => <PatternBody detail={data} />}
    </RemoteView>
  );
}
