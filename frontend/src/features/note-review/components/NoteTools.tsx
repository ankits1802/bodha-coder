"use client";

import { useState } from "react";
import { DefensePacketButton } from "@/components/shared/defense/DefensePacketButton";
import { ReasonDialog } from "@/components/shared/ReasonDialog";
import { Button } from "@/components/ui/Button";
import { DownloadButton } from "@/components/ui/DownloadButton";
import { Select } from "@/components/ui/Select";
import { downloadAuditPackage } from "@/lib/api/defensibility";
import { downloadWordOriginal, voidNotes } from "@/lib/api/notes";
import { downloadSource } from "@/lib/api/sources";
import type { NoteHeader } from "@/lib/api/types";
import { VISIT_TYPES } from "@/lib/labels";
import { pageRuns } from "@/lib/pageRuns";
import { VOID_REASON_MAX, VOID_REASON_MIN } from "@/lib/validation";
import type { ReadAgainReason, ReviewPermissions } from "../permissions";
import { REVIEW_TEXT } from "../strings";
import { AssigneeControl } from "./AssigneeControl";
import { PayerSelect } from "./PayerSelect";

interface NoteToolsProps {
  note: NoteHeader;
  permissions: ReviewPermissions;
  readAgain: ReadAgainReason | null;
  pending: boolean;
  onVisitType: (visitType: string) => void;
  onReadAgain: () => void;
  onReopen: (() => void) | null;
  onChanged: () => void;
  onVoided: () => void;
}

const words = REVIEW_TEXT.tools;
const VOID_TEXT = {
  title: words.voidTitle,
  reason: words.voidReason,
  submit: words.confirm,
  cancel: words.keep,
  invalid: words.voidTooShort,
};

export function NoteTools({ note, permissions, readAgain, pending, onVisitType, onReadAgain, onReopen, onChanged, onVoided }: NoteToolsProps) {
  const { source } = note;
  const [voiding, setVoiding] = useState(false);
  const visitTypes: readonly string[] = VISIT_TYPES.includes(note.visit_type as (typeof VISIT_TYPES)[number])
    ? VISIT_TYPES
    : [note.visit_type, ...VISIT_TYPES];

  return (
    <section aria-label={words.label} className="flex flex-wrap items-center gap-3">
      <AssigneeControl note={note} />
      {permissions.editVisitType ? (
        <Select
          variant="filter"
          label={words.visitType}
          value={note.visit_type}
          options={visitTypes.map((visitType) => ({ value: visitType, label: visitType }))}
          onChange={onVisitType}
        />
      ) : null}
      {permissions.setPayer ? <PayerSelect noteId={note.id} payer={note.payer} onChanged={onChanged} /> : null}
      {permissions.readAgain && readAgain ? (
        <Button size="sm" onClick={onReadAgain} pending={pending}>
          {words.readAgain[readAgain]}
        </Button>
      ) : null}
      {onReopen ? (
        <Button size="sm" onClick={onReopen} pending={pending}>
          {REVIEW_TEXT.banner.reopen}
        </Button>
      ) : null}
      {source ? (
        <DownloadButton
          size="sm"
          label={words.originalFile(pageRuns(source.pages), source.pages.length)}
          fileName={words.originalFileName}
          download={() => downloadSource(source.id)}
        />
      ) : null}
      {note.word_original ? (
        <DownloadButton size="sm" label={words.wordOriginal} fileName={words.wordOriginalFile} download={() => downloadWordOriginal(note.id)} />
      ) : null}
      <DefensePacketButton noteId={note.id} size="sm" />
      {permissions.auditPackage ? (
        <DownloadButton size="sm" label={words.auditPackage} fileName={words.auditPackageFile} download={() => downloadAuditPackage(note.id)} />
      ) : null}
      {permissions.voidNote ? (
        <Button size="sm" variant="plain" onClick={() => setVoiding(true)}>
          {words.void}
        </Button>
      ) : null}
      {voiding ? (
        <ReasonDialog
          destructive
          text={VOID_TEXT}
          minLength={VOID_REASON_MIN}
          maxLength={VOID_REASON_MAX}
          onClose={() => setVoiding(false)}
          onDone={onVoided}
          submit={(reason) => voidNotes([note.id], reason)}
        />
      ) : null}
    </section>
  );
}
