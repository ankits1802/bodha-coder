"use client";

import { ReasonDialog } from "@/components/shared/ReasonDialog";
import type { SignatureGate } from "@/components/shared/signature/useSignatureGate";
import { UserFacingError } from "@/lib/api/errors";
import { decideCompliance, flagNote } from "@/lib/api/notes";
import type { Finding, FixItem, NoteDetail } from "@/lib/api/types";
import { COMPLIANCE_REASON_MAX } from "@/lib/validation";
import { REVIEW_TEXT } from "../strings";
import { AskProviderDialog } from "./AskProviderDialog";

export type OpenDialog = "ask" | "flag" | "keep" | null;

interface ReviewDialogsProps {
  open: OpenDialog;
  detail: NoteDetail;
  questions: Finding[];
  fixes: FixItem[];
  onClose: () => void;
  onChanged: () => void;
  onComplianceDone: (message: string) => void;
  gate: SignatureGate;
  saved: () => Promise<boolean>;
  claimVersion: () => string | null;
}

const FLAG_TEXT = { ...REVIEW_TEXT.flagDialog, invalid: REVIEW_TEXT.flagDialog.tooShort };
const KEEP_TEXT = { ...REVIEW_TEXT.keepDialog, invalid: REVIEW_TEXT.keepDialog.required };
const FLAG_MAX = 2000;

export function ReviewDialogs({ open, detail, questions, fixes, onClose, onChanged, onComplianceDone, gate, saved, claimVersion }: ReviewDialogsProps) {
  const noteId = detail.note.id;
  if (open === "ask") {
    const inCompliance = detail.note.lane === "compliance";
    const onSent = inCompliance ? () => onComplianceDone(REVIEW_TEXT.complianceDone.ask) : onChanged;
    return <AskProviderDialog detail={detail} questions={questions} fixes={fixes} onClose={onClose} onSent={onSent} />;
  }
  if (open === "flag") {
    return <ReasonDialog text={FLAG_TEXT} minLength={3} maxLength={FLAG_MAX} onClose={onClose} onDone={onChanged} submit={(reason) => flagNote(noteId, reason)} />;
  }
  if (open === "keep") {
    const keep = gate.gated((reason: string) => decideCompliance(noteId, "keep", reason, claimVersion()));
    return (
      <ReasonDialog
        text={KEEP_TEXT}
        minLength={1}
        maxLength={COMPLIANCE_REASON_MAX}
        onClose={onClose}
        onDone={() => onComplianceDone((detail.note.project ? REVIEW_TEXT.auditDone : REVIEW_TEXT.complianceDone).keep)}
        submit={async (reason: string) => {
          if (!(await saved())) throw new UserFacingError(REVIEW_TEXT.decisionsNotSaved);
          return keep(reason);
        }}
      />
    );
  }
  return null;
}
