import { noteStatus, type NoteStatusView } from "@/components/shared/noteStatus";
import { StatusDot } from "@/components/ui/StatusDot";
import type { EmAction, NoteHeader } from "@/lib/api/types";
import { formatCalendarDay, formatDueIn } from "@/lib/format";
import { REVIEW_TEXT } from "../strings";

interface NoteHeadingProps {
  note: NoteHeader;
  placeLabel: string;
  emAction: EmAction | null;
}

export function headingStatus(note: NoteHeader, emAction: EmAction | null): NoteStatusView {
  const status = noteStatus({ ...note, em_action: emAction });
  const verdict = note.status === "audited" ? note.project?.verdict : null;
  return verdict ? { ...status, label: REVIEW_TEXT.banner.audited(verdict.code, verdict.by) } : status;
}

function HeadingDots({ note, emAction }: Pick<NoteHeadingProps, "note" | "emAction">) {
  const due = formatDueIn(note.due_at);
  const status = headingStatus(note, emAction);
  return (
    <>
      <StatusDot tone={status.tone}>{status.label}</StatusDot>
      {note.status === "ready" ? <StatusDot tone={due.overdue ? "bad" : "warn"}>{due.overdue ? REVIEW_TEXT.overdue : REVIEW_TEXT.due(due.text)}</StatusDot> : null}
    </>
  );
}

export function CompactNoteHeading({ note, emAction }: Pick<NoteHeadingProps, "note" | "emAction">) {
  const facts = [REVIEW_TEXT.ageSex(note.patient_age, note.patient_sex), note.visit_type].filter(Boolean);
  return (
    <header className="flex min-w-0 flex-1 items-center gap-x-3">
      <h1 className="m-0 flex-none text-headline font-semibold tracking-headline">{note.patient_name ?? REVIEW_TEXT.patientUnknown}</h1>
      <p className="m-0 flex min-w-0 items-center gap-x-2.5 text-subhead whitespace-nowrap text-secondary">
        <span className="min-w-0 truncate">{facts.join(" · ")}</span>
        <HeadingDots note={note} emAction={emAction} />
      </p>
    </header>
  );
}

export function NoteHeading({ note, placeLabel, emAction }: NoteHeadingProps) {
  const parts = [
    REVIEW_TEXT.ageSex(note.patient_age, note.patient_sex),
    REVIEW_TEXT.seen(formatCalendarDay(note.service_date, "long")),
    `${note.provider.name}, ${note.provider.credential}`,
    placeLabel,
    note.visit_type,
  ].filter(Boolean);
  return (
    <header className="flex min-w-0 flex-col gap-1">
      <h1 tabIndex={-1} className="m-0 text-title font-bold tracking-headline">
        {note.patient_name ?? REVIEW_TEXT.patientUnknown}
      </h1>
      <p className="m-0 flex flex-wrap items-center gap-x-2.5 gap-y-1 text-body text-secondary">
        <span>{parts.join(" · ")}</span>
        <HeadingDots note={note} emAction={emAction} />
      </p>
    </header>
  );
}
