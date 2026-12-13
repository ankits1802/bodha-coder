"use client";

import { AuthFrame, ExpiredLink } from "@/components/shared/AuthFrame";
import { LoadingState } from "@/components/ui/LoadingState";
import { useFragmentToken } from "@/hooks/useFragmentToken";
import { useRemote } from "@/hooks/useRemote";
import { SIGN_UP_PATH } from "@/lib/api/auth";
import { getJoinPage } from "@/lib/api/signupJoin";
import { JoinChoices } from "./JoinChoices";
import { SIGN_UP_TEXT } from "./strings";

function Expired() {
  return <ExpiredLink action={{ href: SIGN_UP_PATH, label: SIGN_UP_TEXT.startAgain }} />;
}

function Offer({ token }: { token: string }) {
  const page = useRemote(`join-page:${token}`, () => getJoinPage(token));
  if (page.state.status === "loading") return <LoadingState label={SIGN_UP_TEXT.loading} />;
  if (page.state.status === "error") return <Expired />;
  return <JoinChoices token={token} page={page.state.data} />;
}

export function JoinScreen() {
  const token = useFragmentToken();
  return (
    <AuthFrame>
      {token === undefined ? <LoadingState label={SIGN_UP_TEXT.loading} /> : null}
      {token === null ? <Expired /> : null}
      {token ? <Offer token={token} /> : null}
    </AuthFrame>
  );
}
