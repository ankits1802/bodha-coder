"use client";

import { useState } from "react";
import { Button } from "@/components/ui/Button";
import { RemoteView } from "@/components/ui/RemoteView";
import { useAction } from "@/hooks/useAction";
import { useRemote } from "@/hooks/useRemote";
import { forgetProviderDevice, getProviderRequests } from "@/lib/api/respond";
import { linkChannel, watchExpiry, useSessionRenewal, type SessionHandle } from "./providerSession";
import { RequestSet } from "./RequestSet";
import { RESPOND_TEXT } from "./strings";
import { TopBar } from "./TopBar";

interface SessionViewProps {
  providerToken: string;
  hidden: boolean;
  onExpired: () => void;
  onRenewed: (providerToken: string) => void;
}

const REMOTE_TEXT = { loading: RESPOND_TEXT.loading, empty: "", retry: RESPOND_TEXT.retry };

export function SessionView({ providerToken, hidden, onExpired, onRenewed }: SessionViewProps) {
  const remote = useRemote("respond-session", () => watchExpiry(getProviderRequests(providerToken), onExpired));
  const onActivity = useSessionRenewal(providerToken, onRenewed, onExpired);
  const forget = useAction(() => watchExpiry(forgetProviderDevice(providerToken), onExpired));
  const [forgotten, setForgotten] = useState(false);
  const session: SessionHandle = { channel: linkChannel(providerToken, onExpired), onActivity, reload: remote.reload };
  const data = remote.state.status === "success" ? remote.state.data : null;

  return (
    <div hidden={hidden} className="flex min-h-screen flex-col bg-page">
      <TopBar practiceName={data?.practice_name} providerName={data?.provider_name} />
      <main className="mx-auto flex w-full max-w-200 flex-1 flex-col gap-7 px-4 pt-9 pb-12 sm:px-8">
        <h1 className="sr-only">{RESPOND_TEXT.pageTitle}</h1>
        <RemoteView state={remote.state} text={REMOTE_TEXT} onRetry={remote.reload}>
          {(loaded) => <RequestSet data={loaded} session={session} />}
        </RemoteView>
        {forgotten ? null : (
          <Button
            variant="plain"
            size="sm"
            className="self-center"
            pending={forget.pending}
            onClick={() => void forget.run().then((outcome) => setForgotten(outcome.ok))}
          >
            {RESPOND_TEXT.forgetDevice}
          </Button>
        )}
      </main>
    </div>
  );
}
