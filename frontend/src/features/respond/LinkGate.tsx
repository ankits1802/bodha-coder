"use client";

import { useEffect } from "react";
import { LoadingState } from "@/components/ui/LoadingState";
import { RemoteView } from "@/components/ui/RemoteView";
import { forgettingRefusedLink } from "@/hooks/useLinkToken";
import { useRemote } from "@/hooks/useRemote";
import { openProviderLink } from "@/lib/api/respond";
import type { RespondLink } from "@/lib/api/types";
import { formatDay } from "@/lib/format";
import { RESPOND_TEXT } from "./strings";
import { VerifyPanel } from "./VerifyPanel";

interface LinkGateProps {
  token: string;
  expired: boolean;
  onVerified: (providerToken: string) => void;
}

const REMOTE_TEXT = { loading: RESPOND_TEXT.loading, empty: "", retry: RESPOND_TEXT.retry };

export function ClosedLines({ link }: { link: RespondLink }) {
  if (link.closed.length === 0) return null;
  return (
    <ul className="m-0 flex list-none flex-col gap-1 p-0 text-center text-body text-secondary">
      {link.closed.map((item, index) => (
        <li key={`${item.status}-${index}`}>{RESPOND_TEXT.closedLine(item.status, item.at ? formatDay(new Date(item.at), "year") : null)}</li>
      ))}
    </ul>
  );
}

function Gate({ token, expired, link, onVerified }: LinkGateProps & { link: RespondLink }) {
  if (!link.can_verify) {
    return (
      <div className="mx-auto flex w-full max-w-90 flex-col gap-4 py-16">
        <h1 className="m-0 text-center text-title2 font-bold tracking-headline">{RESPOND_TEXT.closedTitle}</h1>
        <p className="m-0 text-center text-subhead text-secondary">{link.practice_name}</p>
        <ClosedLines link={link} />
      </div>
    );
  }
  return (
    <div className="mx-auto flex w-full max-w-90 flex-col gap-4 py-16">
      <p className="m-0 text-center text-subhead text-secondary">
        {RESPOND_TEXT.practiceWaiting(link.practice_name, link.open_requests)}
      </p>
      <ClosedLines link={link} />
      <VerifyPanel token={token} expired={expired} onVerified={onVerified} />
    </div>
  );
}

export function LinkGate({ token, expired, onVerified }: LinkGateProps) {
  const remote = useRemote(`respond-link:${token}:${expired ? "again" : "first"}`, () => forgettingRefusedLink(openProviderLink(token)));
  const remembered = remote.state.status === "success" ? remote.state.data.provider_token : null;

  useEffect(() => {
    if (remembered) onVerified(remembered);
  }, [remembered, onVerified]);

  return (
    <RemoteView state={remote.state} text={REMOTE_TEXT} onRetry={remote.reload}>
      {(link) =>
        link.provider_token ? (
          <LoadingState label={RESPOND_TEXT.loading} />
        ) : (
          <Gate token={token} expired={expired} link={link} onVerified={onVerified} />
        )
      }
    </RemoteView>
  );
}
