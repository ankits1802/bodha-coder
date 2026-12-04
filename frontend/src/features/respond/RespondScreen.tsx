"use client";

import { useState, type ReactNode } from "react";
import { ErrorState } from "@/components/ui/ErrorState";
import { LoadingState } from "@/components/ui/LoadingState";
import { useFragmentToken } from "@/hooks/useFragmentToken";
import { LinkGate } from "./LinkGate";
import { SessionView } from "./SessionView";
import { RESPOND_TEXT } from "./strings";
import { TopBar } from "./TopBar";

function Frame({ children }: { children: ReactNode }) {
  return (
    <div className="flex min-h-screen flex-col bg-page">
      <TopBar />
      <main className="flex-1 px-4">{children}</main>
    </div>
  );
}

export function RespondScreen() {
  const token = useFragmentToken();
  const [providerToken, setProviderToken] = useState<string | null>(null);
  const [expired, setExpired] = useState(false);

  if (token === undefined) {
    return (
      <Frame>
        <LoadingState label={RESPOND_TEXT.loading} />
      </Frame>
    );
  }
  if (token === null) {
    return (
      <Frame>
        <ErrorState message={RESPOND_TEXT.invalidLink} />
      </Frame>
    );
  }

  function verified(next: string): void {
    setProviderToken(next);
    setExpired(false);
  }

  return (
    <>
      {providerToken ? (
        <SessionView providerToken={providerToken} hidden={expired} onExpired={() => setExpired(true)} onRenewed={setProviderToken} />
      ) : null}
      {providerToken === null || expired ? (
        <Frame>
          <LinkGate token={token} expired={expired} onVerified={verified} />
        </Frame>
      ) : null}
    </>
  );
}
