"use client";

import { useState } from "react";
import { Button } from "@/components/ui/Button";
import { InlineAlert } from "@/components/ui/InlineAlert";
import { Panel } from "@/components/ui/Panel";
import { useAction } from "@/hooks/useAction";
import { signProviderRequests } from "@/lib/api/respond";
import type { ProviderRequest, SignatureView, SignedAddendum } from "@/lib/api/types";
import { isComplete, signItems, type RequestDrafts } from "./answers";
import { watchExpiry, type SessionHandle } from "./providerSession";
import { ProviderSignature } from "./ProviderSignature";
import { RESPOND_TEXT } from "./strings";
import { useProviderSigning } from "./useProviderSigning";

interface SignAllPanelProps {
  requests: ProviderRequest[];
  drafts: RequestDrafts;
  providerName: string;
  remembered: SignatureView | null;
  session: SessionHandle;
  onSigned: (signed: SignedAddendum[]) => void;
}

export function unansweredCount(requests: ProviderRequest[], drafts: RequestDrafts): number {
  return requests.filter((request) => !isComplete(request.questions, drafts[request.id]?.answers ?? {})).length;
}

export function SignAllPanel({ requests, drafts, providerName, remembered, session, onSigned }: SignAllPanelProps) {
  const signing = useProviderSigning(remembered, providerName);
  const [confirmed, setConfirmed] = useState(false);
  const attestation = requests[0]?.attestation ?? "";
  const missing = unansweredCount(requests, drafts);
  const sign = useAction(async () => {
    const choice = await watchExpiry(signing.choose(session.providerToken), session.onExpired);
    const body = { items: signItems(requests, drafts), confirmed: true, attestation, ...choice };
    return watchExpiry(signProviderRequests(session.providerToken, body), session.onExpired);
  });
  const ready = missing === 0 && confirmed && signing.ready;

  async function submit(): Promise<void> {
    if (!ready) return;
    const outcome = await sign.run();
    if (outcome.ok) onSigned(outcome.value.signed);
  }

  return (
    <Panel aria-label={RESPOND_TEXT.signAll(requests.length)} className="flex flex-col gap-3.5 px-5 py-4.5">
      <ProviderSignature signing={signing} disabled={sign.pending} />
      <label className="flex cursor-pointer items-center gap-3 text-body">
        <input
          type="checkbox"
          checked={confirmed}
          onChange={(event) => setConfirmed(event.target.checked)}
          className="size-5 flex-none accent-label"
        />
        {attestation}
      </label>
      {missing > 0 ? <p className="m-0 text-subhead text-secondary">{RESPOND_TEXT.toAnswer(missing)}</p> : null}
      {sign.error ? <InlineAlert tone="bad">{sign.error}</InlineAlert> : null}
      <Button variant="primary" size="lg" className="w-full" disabled={!ready} pending={sign.pending} onClick={() => void submit()}>
        {RESPOND_TEXT.signAll(requests.length)}
      </Button>
      <span className="text-center text-footnote text-tertiary">{RESPOND_TEXT.signedAs(providerName)}</span>
    </Panel>
  );
}
