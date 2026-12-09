import { noteStatus } from "@/components/shared/noteStatus";
import { StatusDot } from "@/components/ui/StatusDot";
import type { NoteHeader } from "@/lib/api/types";
import { formatCalendarDay, formatDueIn } from "@/lib/format";
import { REVIEW_TEXT } from "../strings";

interface NoteHeadingProps {
  note: NoteHeader;
  placeLabel: string;
}

export function NoteHeading({ note, placeLabel }: NoteHeadingProps) {
  const due = formatDueIn(note.due_at);
  const status = noteStatus(note);
  const parts = [
    REVIEW_TEXT.ageSex(note.patient_age, note.patient_sex),
    REVIEW_TEXT.seen(formatCalendarDay(note.service_date, "long")),
    `${note.provider.name}, ${note.provider.credential}`,
    placeLabel,
    note.visit_type,
  ].filter(Boolean);
  return (
    <header className="flex min-w-0 flex-col gap-1">
      <h1 className="m-0 text-title font-bold tracking-headline">{note.patient_name ?? REVIEW_TEXT.patientUnknown}</h1>
      <p className="m-0 flex flex-wrap items-center gap-x-2.5 gap-y-1 text-body text-secondary">
        <span>{parts.join(" · ")}</span>
        <StatusDot tone={status.tone}>{status.label}</StatusDot>
        {note.status === "ready" ? <StatusDot tone={due.overdue ? "bad" : "warn"}>{due.overdue ? REVIEW_TEXT.overdue : REVIEW_TEXT.due(due.text)}</StatusDot> : null}
      </p>
    </header>
  );
}
