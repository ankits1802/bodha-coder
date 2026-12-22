"use client";

import { Button } from "@/components/ui/Button";
import { RemoteView } from "@/components/ui/RemoteView";
import { useAction } from "@/hooks/useAction";
import { useRemote } from "@/hooks/useRemote";
import { forgetProviderDevice, getProviderRequests } from "@/lib/api/respond";
import { linkChannel, watchExpiry, useSessionRenewal, type SessionHandle } from "./providerSession";
import { RequestSet } from "./RequestSet";
import { useSessionEnd } from "./sessionEnd";
import { RESPOND_TEXT } from "./strings";
import { TopBar } from "./TopBar";

interface SessionViewProps {
  link: string;
  providerToken: string;
  hidden: boolean;
  onExpired: () => void;
  onRenewed: (providerToken: string) => void;
  onForgotten: () => void;
}

const REMOTE_TEXT = { loading: RESPOND_TEXT.loading, empty: "", retry: RESPOND_TEXT.retry };

export function SessionView({ link, providerToken, hidden, onExpired, onRenewed, onForgotten }: SessionViewProps) {
  const remote = useRemote(`respond-session:${link}`, () => watchExpiry(getProviderRequests(providerToken), onExpired));
  const onActivity = useSessionRenewal(providerToken, onRenewed, onExpired);
  const forget = useAction(() => watchExpiry(forgetProviderDevice(providerToken), onExpired));
  const session: SessionHandle = { channel: linkChannel(providerToken, onExpired), token: providerToken, onActivity, reload: remote.reload };
  const data = remote.state.status === "success" ? remote.state.data : null;

  useSessionEnd(providerToken, onExpired);

  async function forgetDevice(): Promise<void> {
    if ((await forget.run()).ok) onForgotten();
  }

  return (
    <div hidden={hidden} className="flex min-h-screen flex-col bg-page">
      <TopBar practiceName={data?.practice_name} providerName={data?.provider_name} />
      <main className="flex w-full flex-1 flex-col gap-7 px-4 pt-9 pb-12 sm:px-8">
        <h1 className="sr-only">{RESPOND_TEXT.pageTitle}</h1>
        <RemoteView state={remote.state} text={REMOTE_TEXT} onRetry={remote.reload}>
          {(loaded) => <RequestSet data={loaded} session={session} />}
        </RemoteView>
        <Button variant="plain" size="sm" className="self-center" pending={forget.pending} onClick={() => void forgetDevice()}>
          {RESPOND_TEXT.forgetDevice}
        </Button>
      </main>
    </div>
  );
}
