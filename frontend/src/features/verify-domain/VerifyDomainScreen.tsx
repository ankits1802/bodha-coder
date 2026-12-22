"use client";

import { useState } from "react";
import { AuthFrame, AuthTitle, ExpiredLink } from "@/components/shared/AuthFrame";
import { Button } from "@/components/ui/Button";
import { InlineAlert } from "@/components/ui/InlineAlert";
import { LoadingState } from "@/components/ui/LoadingState";
import { useAction } from "@/hooks/useAction";
import { forgetLinkToken, forgettingRefusedLink, useLinkToken } from "@/hooks/useLinkToken";
import { SIGN_IN_PATH } from "@/lib/api/client";
import { verifyDomainLink } from "@/lib/api/domainVerification";
import type { VerifiedDomain } from "@/lib/api/types";
import { VERIFY_DOMAIN_TEXT } from "./strings";

const words = VERIFY_DOMAIN_TEXT;

function confirmDomain(token: string): Promise<VerifiedDomain> {
  return forgettingRefusedLink(verifyDomainLink(token));
}

function Confirm({ token }: { token: string }) {
  const confirm = useAction(confirmDomain);
  const [verified, setVerified] = useState<VerifiedDomain | null>(null);

  async function run(): Promise<void> {
    const outcome = await confirm.run(token);
    if (!outcome.ok) return;
    forgetLinkToken();
    setVerified(outcome.value);
  }

  if (verified) return <InlineAlert tone="ok">{words.verified(verified.domain, verified.practice_name)}</InlineAlert>;
  return (
    <div className="flex flex-col gap-4">
      <AuthTitle>{words.title}</AuthTitle>
      {confirm.error ? <InlineAlert tone="bad">{confirm.error}</InlineAlert> : null}
      <Button variant="primary" size="lg" className="w-full" pending={confirm.pending} onClick={() => void run()}>
        {words.confirm}
      </Button>
    </div>
  );
}

export function VerifyDomainScreen() {
  const token = useLinkToken();
  return (
    <AuthFrame>
      {token === undefined ? <LoadingState label={words.loading} /> : null}
      {token === null ? <ExpiredLink action={{ href: SIGN_IN_PATH, label: words.signIn }} /> : null}
      {token ? <Confirm key={token} token={token} /> : null}
    </AuthFrame>
  );
}
