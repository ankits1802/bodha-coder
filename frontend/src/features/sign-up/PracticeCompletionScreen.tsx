"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { AuthFrame, AuthTitle, ExpiredLink } from "@/components/shared/AuthFrame";
import { ErrorState } from "@/components/ui/ErrorState";
import { LoadingState } from "@/components/ui/LoadingState";
import { useRemote } from "@/hooks/useRemote";
import { useSignInOptions } from "@/hooks/useSignInOptions";
import { SIGN_UP_PATH, isSignedIn, mfaReturnPath } from "@/lib/api/auth";
import { getPendingIdentity } from "@/lib/api/signup";
import type { LoginResult, PendingIdentity, SignUpOptions } from "@/lib/api/types";
import { homeFor } from "@/lib/roles";
import { CompletionForm } from "./CompletionForm";
import { IdentityJoin } from "./IdentityJoin";
import { openPage } from "@/lib/openPage";
import { SIGN_UP_TEXT } from "./strings";

function Expired() {
  return <ExpiredLink action={{ href: SIGN_UP_PATH, label: SIGN_UP_TEXT.startAgain }} />;
}

interface ChoiceProps {
  identity: PendingIdentity;
  options: SignUpOptions;
  onCreated: (result: LoginResult) => void;
}

function Completion({ identity, options, onCreated }: ChoiceProps) {
  const [own, setOwn] = useState(false);
  if (identity.join && !own) {
    return <IdentityJoin identity={identity} offer={identity.join} onSignedIn={onCreated} onOwn={() => setOwn(true)} />;
  }
  return <CompletionForm identity={identity} options={options} onCreated={onCreated} />;
}

export function PracticeCompletionScreen() {
  const router = useRouter();
  const identity = useRemote("pending-identity", getPendingIdentity);
  const options = useSignInOptions();
  const pending = identity.state;
  const config = options.state;

  function created(result: LoginResult): void {
    if (isSignedIn(result)) router.replace(homeFor(result.user));
    else openPage(mfaReturnPath(result));
  }

  return (
    <AuthFrame>
      <AuthTitle>{SIGN_UP_TEXT.completeTitle}</AuthTitle>
      {pending.status === "loading" || config.status === "loading" ? <LoadingState label={SIGN_UP_TEXT.loading} /> : null}
      {pending.status === "error" ? <Expired /> : null}
      {pending.status === "success" && config.status === "error" ? (
        <ErrorState message={config.error} retryLabel={SIGN_UP_TEXT.retry} onRetry={options.reload} />
      ) : null}
      {pending.status === "success" && config.status === "success" ? (
        <Completion identity={pending.data} options={config.data.signup} onCreated={created} />
      ) : null}
    </AuthFrame>
  );
}
