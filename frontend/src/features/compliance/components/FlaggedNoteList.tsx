"use client";

import Link from "next/link";
import { noteStatus } from "@/components/shared/noteStatus";
import { Chevron } from "@/components/ui/Chevron";
import { RemoteView } from "@/components/ui/RemoteView";
import { StatusDot } from "@/components/ui/StatusDot";
import { useRemote } from "@/hooks/useRemote";
import type { FlaggedNote } from "@/lib/api/types";
import { getFlaggedNotes } from "@/lib/api/work";
import { formatCalendarDay } from "@/lib/format";
import { notePath } from "@/lib/paths";
import { COMPLIANCE_TEXT } from "../strings";

const words = COMPLIANCE_TEXT.flaggedProviders;
const REMOTE_TEXT = { loading: words.notesLoading, empty: words.notesEmpty, retry: words.retry };

function FlaggedNoteRow({ note }: { note: FlaggedNote }) {
  const status = noteStatus(note);
  return (
    <li>
      <Link href={notePath(note.id)} className="flex flex-wrap items-center gap-x-4 gap-y-1.5 py-3 pr-4.5 pl-8 hover:bg-row-hover">
        <span className="flex min-w-0 flex-1 basis-56 flex-col gap-0.5">
          <span className="truncate font-semibold">{note.patient_name ?? note.file_name}</span>
          <span className="text-subhead text-secondary">{words.meta(formatCalendarDay(note.service_date), note.flagged_by_name)}</span>
          {note.flag_reason ? <span className="text-callout text-label-soft">{note.flag_reason}</span> : null}
        </span>
        <StatusDot tone={status.tone}>{status.label}</StatusDot>
        <Chevron />
      </Link>
    </li>
  );
}

interface FlaggedNoteListProps {
  providerId: string;
  providerName: string;
  month: string;
}

export function FlaggedNoteList({ providerId, providerName, month }: FlaggedNoteListProps) {
  const notes = useRemote(`flagged-notes:${providerId}:${month}`, () => getFlaggedNotes(providerId, month));
  return (
    <RemoteView state={notes.state} text={REMOTE_TEXT} isEmpty={(data) => data.items.length === 0} onRetry={notes.reload}>
      {(data) => (
        <ul aria-label={words.notesLabel(providerName)} className="m-0 list-none divide-y divide-hairline border-t border-hairline p-0">
          {data.items.map((note) => (
            <FlaggedNoteRow key={note.id} note={note} />
          ))}
        </ul>
      )}
    </RemoteView>
  );
}
