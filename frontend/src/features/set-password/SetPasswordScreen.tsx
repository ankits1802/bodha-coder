"use client";

import { useState } from "react";
import { AuthFrame, ExpiredLink } from "@/components/shared/AuthFrame";
import { ButtonLink } from "@/components/ui/ButtonLink";
import { InlineAlert } from "@/components/ui/InlineAlert";
import { LoadingState } from "@/components/ui/LoadingState";
import { useAction } from "@/hooks/useAction";
import { forgetLinkToken, forgettingRefusedLink, useLinkToken } from "@/hooks/useLinkToken";
import { FORGOT_PASSWORD_PATH, setPassword } from "@/lib/api/auth";
import { SIGN_IN_PATH } from "@/lib/api/client";
import { ApiError, sentence } from "@/lib/api/errors";
import type { LoginResult } from "@/lib/api/types";
import { enterPractice } from "@/lib/session/practiceEntry";
import { PasswordForm } from "./PasswordForm";
import { SET_PASSWORD_TEXT } from "./strings";

const PASSWORD_SAVED = "password_saved";

type Saved = { entry: LoginResult } | { notice: string };

async function savePassword(token: string, password: string): Promise<Saved> {
  try {
    return { entry: await forgettingRefusedLink(setPassword(token, password)) };
  } catch (error) {
    if (error instanceof ApiError && error.code === PASSWORD_SAVED) return { notice: sentence(error.message) };
    throw error;
  }
}

function NewLink() {
  return (
    <ButtonLink href={FORGOT_PASSWORD_PATH} size="sm" className="self-center">
      {SET_PASSWORD_TEXT.newLink}
    </ButtonLink>
  );
}

function SignInLater({ notice }: { notice: string }) {
  return (
    <div className="flex flex-col gap-3">
      <InlineAlert tone="warn">{notice}</InlineAlert>
      <ButtonLink href={SIGN_IN_PATH} size="sm" className="self-center">
        {SET_PASSWORD_TEXT.signIn}
      </ButtonLink>
    </div>
  );
}

function Content({ token }: { token: string | null | undefined }) {
  const save = useAction(savePassword);
  const [entering, setEntering] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);

  async function submit(password: string): Promise<void> {
    if (!token) return;
    const outcome = await save.run(token, password);
    if (!outcome.ok) return;
    forgetLinkToken();
    if ("notice" in outcome.value) {
      setNotice(outcome.value.notice);
      return;
    }
    setEntering(true);
    enterPractice(outcome.value.entry);
  }

  if (token === undefined) return <LoadingState label={SET_PASSWORD_TEXT.loading} />;
  if (token === null) return <ExpiredLink action={{ href: FORGOT_PASSWORD_PATH, label: SET_PASSWORD_TEXT.newLink }} />;
  if (notice) return <SignInLater notice={notice} />;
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
