"use client";

import { useState, type FormEvent } from "react";
import { AuthTitle } from "@/components/shared/AuthFrame";
import { Button } from "@/components/ui/Button";
import { Field } from "@/components/ui/Field";
import { InlineAlert } from "@/components/ui/InlineAlert";
import { PasswordInput } from "@/components/ui/PasswordInput";
import { isPasswordTooLong, PASSWORD_MAX_BYTES, PASSWORD_MIN_LENGTH } from "@/lib/validation";
import { SET_PASSWORD_TEXT } from "./strings";

interface PasswordFormProps {
  pending: boolean;
  error: string | null;
  onSubmit: (password: string) => void;
}

interface Problems {
  password: string | null;
  confirm: string | null;
}

function passwordProblem(password: string): string | null {
  if (password.length < PASSWORD_MIN_LENGTH) return SET_PASSWORD_TEXT.tooShort(PASSWORD_MIN_LENGTH);
  return isPasswordTooLong(password) ? SET_PASSWORD_TEXT.tooLong(PASSWORD_MAX_BYTES) : null;
}

function problemsOf(password: string, confirm: string): Problems {
  return {
    password: passwordProblem(password),
    confirm: confirm !== password ? SET_PASSWORD_TEXT.mismatch : null,
  };
}

export function PasswordForm({ pending, error, onSubmit }: PasswordFormProps) {
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [problems, setProblems] = useState<Problems>({ password: null, confirm: null });

  function submit(event: FormEvent<HTMLFormElement>): void {
    event.preventDefault();
    const found = problemsOf(password, confirm);
    setProblems(found);
    if (!found.password && !found.confirm) onSubmit(password);
  }

  return (
    <form onSubmit={submit} noValidate className="flex flex-col gap-4">
      <AuthTitle>{SET_PASSWORD_TEXT.title}</AuthTitle>
      <Field label={SET_PASSWORD_TEXT.password} error={problems.password}>
        {(control) => (
          <PasswordInput
            {...control}
            autoComplete="new-password"
            value={password}
            onChange={(event) => setPassword(event.target.value)}
          />
        )}
      </Field>
      <Field label={SET_PASSWORD_TEXT.confirm} error={problems.confirm}>
        {(control) => (
          <PasswordInput
            {...control}
            autoComplete="new-password"
            value={confirm}
            onChange={(event) => setConfirm(event.target.value)}
          />
        )}
      </Field>
      {error ? <InlineAlert tone="bad">{error}</InlineAlert> : null}
      <Button type="submit" variant="primary" size="lg" pending={pending} className="mt-1 w-full">
        {SET_PASSWORD_TEXT.submit}
      </Button>
    </form>
  );
}
