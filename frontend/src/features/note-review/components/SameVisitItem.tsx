"use client";

import Link from "next/link";
import { ReasonDialog } from "@/components/shared/ReasonDialog";
import { Button } from "@/components/ui/Button";
import { confirmSeparateVisits } from "@/lib/api/notes";
import type { NoteDetail, SameVisitNote } from "@/lib/api/types";
import { notePath } from "@/lib/paths";
import { VOID_REASON_MAX, VOID_REASON_MIN } from "@/lib/validation";
import { REVIEW_TEXT } from "../strings";

const words = REVIEW_TEXT.blockers;
const DIALOG_TEXT = { ...REVIEW_TEXT.separateDialog, invalid: REVIEW_TEXT.separateDialog.tooShort };

interface SameVisitItemProps {
  visit: SameVisitNote;
  onSeparate: ((visit: SameVisitNote) => void) | null;
}

export function SameVisitItem({ visit, onSeparate }: SameVisitItemProps) {
  return (
    <li className="flex min-h-9 flex-wrap items-center gap-x-3 gap-y-1 px-1 py-1">
      <span className="min-w-0 flex-1 text-body text-label">
        {words.sameVisit}{" "}
        <Link href={notePath(visit.note_id)} className="font-medium break-all text-label underline underline-offset-2">
          {visit.file_name}
        </Link>
      </span>
      {onSeparate ? (
        <Button variant="secondary" size="sm" aria-label={words.separateLabel(visit.file_name)} onClick={() => onSeparate(visit)}>
          {words.separate}
        </Button>
      ) : null}
    </li>
  );
}

interface SeparateVisitsDialogProps {
  noteId: string;
  visit: SameVisitNote;
  onClose: () => void;
  onReplace: (detail: NoteDetail) => void;
}

export function SeparateVisitsDialog({ noteId, visit, onClose, onReplace }: SeparateVisitsDialogProps) {
  async function submit(reason: string): Promise<void> {
    onReplace(await confirmSeparateVisits(noteId, visit.note_id, reason));
  }

  return <ReasonDialog text={DIALOG_TEXT} minLength={VOID_REASON_MIN} maxLength={VOID_REASON_MAX} onClose={onClose} onDone={onClose} submit={submit} />;
}
