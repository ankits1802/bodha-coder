import Link from "next/link";
import { noteStatus } from "@/components/shared/noteStatus";
import { Chevron } from "@/components/ui/Chevron";
import { StatusDot } from "@/components/ui/StatusDot";
import type { CopiedTextNote } from "@/lib/api/types";
import { formatCalendarDay } from "@/lib/format";
import { notePath } from "@/lib/paths";
import { COMPLIANCE_TEXT } from "../strings";

export function CopiedNoteRow({ note }: { note: CopiedTextNote }) {
  const status = noteStatus(note);
  return (
    <li>
      <Link href={notePath(note.id)} className="flex flex-wrap items-center gap-x-4 gap-y-1.5 py-2.5 pr-1 hover:bg-row-hover">
        <span className="flex min-w-0 flex-1 basis-56 flex-col gap-0.5">
          <span className="truncate font-semibold">{note.patient_name ?? note.file_name}</span>
          <span className="text-subhead text-secondary">{COMPLIANCE_TEXT.copiedText.seen(formatCalendarDay(note.service_date))}</span>
        </span>
        <StatusDot tone={status.tone}>{status.label}</StatusDot>
        <Chevron />
      </Link>
    </li>
  );
}
