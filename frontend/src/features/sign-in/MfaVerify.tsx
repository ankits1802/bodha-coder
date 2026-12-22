"use client";

import { useState } from "react";
import { AuthTitle } from "@/components/shared/AuthFrame";
import { CodeForm } from "./CodeForm";
import { RecoveryCodeForm } from "./RecoveryCodeForm";
import { SIGN_IN_TEXT } from "./strings";

export interface Submission {
  pending: boolean;
  error: string | null;
  onSubmit: (value: string) => void;
}

interface RecoverySubmission extends Submission {
  onNewPhone: (recoveryCode: string) => void;
}

interface MfaVerifyProps {
  email: string | null;
  code: Submission;
  recovery: RecoverySubmission;
  onCancel: () => void;
}

export function MfaVerify({ email, code, recovery, onCancel }: MfaVerifyProps) {
  const [usingRecovery, setUsingRecovery] = useState(false);
  return (
    <div className="flex flex-col gap-5.5">
      <div className="flex flex-col gap-1 text-center">
        <AuthTitle>{SIGN_IN_TEXT.verifyTitle}</AuthTitle>
        {email ? <p className="m-0 text-body break-all text-secondary">{email}</p> : null}
      </div>
      {usingRecovery ? (
        <RecoveryCodeForm
          {...recovery}
          onCancel={onCancel}
          alternative={{ label: SIGN_IN_TEXT.useSixDigits, onSelect: () => setUsingRecovery(false) }}
        />
      ) : (
        <CodeForm
          {...code}
          onCancel={onCancel}
          alternative={{ label: SIGN_IN_TEXT.useRecoveryCode, onSelect: () => setUsingRecovery(true) }}
        />
      )}
    </div>
  );
}
