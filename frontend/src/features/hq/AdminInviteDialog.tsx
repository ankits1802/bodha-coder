"use client";

import { useState } from "react";
import { InviteDialog, type InvitedPerson } from "@/components/shared/InviteDialog";
import { Field } from "@/components/ui/Field";
import { Input } from "@/components/ui/Input";
import { HQ_TEXT } from "./strings";

const REASON_MIN = 3;
const REASON_MAX = 200;

export interface AdminAppointment extends InvitedPerson {
  reason: string;
}

interface AdminInviteDialogProps {
  title: string;
  formId: string;
  appoint: (appointment: AdminAppointment) => Promise<unknown>;
  onClose: () => void;
  onAppointed: (person: InvitedPerson) => void;
}

export function AdminInviteDialog({ title, formId, appoint, onClose, onAppointed }: AdminInviteDialogProps) {
  const words = HQ_TEXT.adminInvite;
  const [reason, setReason] = useState("");
  const [touched, setTouched] = useState(false);
  const tooShort = reason.trim().length < REASON_MIN;

  function ready(): boolean {
    setTouched(true);
    return !tooShort;
  }

  return (
    <InviteDialog
      title={title}
      formId={formId}
      submitLabel={words.submit}
      ready={ready}
      invite={(person) => appoint({ ...person, reason: reason.trim() })}
      onClose={onClose}
      onInvited={onAppointed}
    >
      <Field label={words.reason} error={touched && tooShort ? words.reasonError : null}>
        {(control) => (
          <Input
            {...control}
            maxLength={REASON_MAX}
            value={reason}
            onChange={(event) => setReason(event.target.value)}
            onBlur={() => setTouched(true)}
          />
        )}
      </Field>
    </InviteDialog>
  );
}
