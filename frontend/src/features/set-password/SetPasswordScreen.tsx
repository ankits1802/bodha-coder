"use client";

import { useState } from "react";
import { AuthFrame, ExpiredLink } from "@/components/shared/AuthFrame";
import { ButtonLink } from "@/components/ui/ButtonLink";
import { LoadingState } from "@/components/ui/LoadingState";
import { useAction } from "@/hooks/useAction";
import { forgetLinkToken, forgettingRefusedLink, useLinkToken } from "@/hooks/useLinkToken";
import { FORGOT_PASSWORD_PATH, setPassword } from "@/lib/api/auth";
import type { LoginResult } from "@/lib/api/types";
import { enterPractice } from "@/lib/session/practiceEntry";
import { PasswordForm } from "./PasswordForm";
import { SET_PASSWORD_TEXT } from "./strings";

function savePassword(token: string, password: string): Promise<LoginResult> {
  return forgettingRefusedLink(setPassword(token, password));
}

function NewLink() {
  return (
    <ButtonLink href={FORGOT_PASSWORD_PATH} size="sm" className="self-center">
      {SET_PASSWORD_TEXT.newLink}
    </ButtonLink>
  );
}

function Content({ token }: { token: string | null | undefined }) {
  const save = useAction(savePassword);
  const [entering, setEntering] = useState(false);

  async function submit(password: string): Promise<void> {
    if (!token) return;
    const outcome = await save.run(token, password);
    if (!outcome.ok) return;
    forgetLinkToken();
    setEntering(true);
    enterPractice(outcome.value);
  }

  if (token === undefined) return <LoadingState label={SET_PASSWORD_TEXT.loading} />;
  if (token === null) return <ExpiredLink action={{ href: FORGOT_PASSWORD_PATH, label: SET_PASSWORD_TEXT.newLink }} />;
  if (entering) return <LoadingState label={SET_PASSWORD_TEXT.entering} />;
  return (
    <div className="flex flex-col gap-3">
      <PasswordForm pending={save.pending} error={save.error} onSubmit={(value) => void submit(value)} />
      {save.error ? <NewLink /> : null}
    </div>
  );
}

export function SetPasswordScreen() {
  const token = useLinkToken();
  return (
    <AuthFrame>
      <Content key={token} token={token} />
    </AuthFrame>
  );
}
