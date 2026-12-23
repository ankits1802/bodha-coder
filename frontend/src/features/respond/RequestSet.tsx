"use client";

import { useState } from "react";
import { EmptyState } from "@/components/ui/EmptyState";
import { Panel } from "@/components/ui/Panel";
import type { ProviderRequest, ProviderRequests, SignedAddendum } from "@/lib/api/types";
import { isSignable, storedDraft, storedDrafts, type RequestDraft, type RequestDrafts } from "./answers";
import { LevelSide } from "./LevelSide";
import type { NotePlacement } from "./providerNote";
import type { SessionHandle } from "./providerSession";
import { visitHeading } from "./RequestHeader";
import { RequestSection } from "./RequestSection";
import { SignAllPanel } from "./SignAllPanel";
import { SignedPanel } from "./SignedPanel";
import { RESPOND_TEXT } from "./strings";

interface RequestSetProps {
  data: ProviderRequests;
  session: SessionHandle;
  note?: NotePlacement;
}

function SignedList({ title, requests, signed }: { title: string; requests: ProviderRequest[]; signed: SignedAddendum[] }) {
  const byId = new Map(requests.map((request) => [request.id, request]));
  return (
    <section aria-label={title} className="flex flex-col gap-4">
      <h2 className="m-0 font-sans text-title3 font-semibold tracking-headline">{title}</h2>
      {signed.map((item) => {
        const request = byId.get(item.request_id);
        if (!request) return null;
        return (
          <SignedPanel
            key={item.request_id}
            title={visitHeading(request)}
            addendumText={item.addendum_text}
            serviceDate={request.service_date}
            answeredAt={request.answered_at}
          />
        );
      })}
    </section>
  );
}

function asSigned(requests: ProviderRequest[]): SignedAddendum[] {
  return requests.map((request) => ({ request_id: request.id, addendum_text: request.addendum_text ?? "" }));
}

export function RequestSet({ data, session, note = "inline" }: RequestSetProps) {
  const [signed, setSigned] = useState<SignedAddendum[]>([]);
  const [changed, setChanged] = useState<RequestDrafts>({});
  const levels = data.requests.filter((request) => request.status === "sent" && request.level_change !== null);
  const signedNow = new Set(signed.map((item) => item.request_id));
  const earlier = data.requests.filter((request) => request.status === "answered" && request.addendum_text && !signedNow.has(request.id));
  const waiting = data.requests.filter((request) => isSignable(request) && !signedNow.has(request.id));
  const drafts = { ...storedDrafts(waiting), ...changed };

  function change(requestId: string, draft: RequestDraft): void {
    setChanged((current) => ({ ...current, [requestId]: draft }));
  }

  return (
    <div className="flex flex-col gap-7">
      {signed.length > 0 ? <SignedList title={RESPOND_TEXT.signedTitle(signed.length)} requests={data.requests} signed={signed} /> : null}
      {waiting.map((request) => (
        <RequestSection
          key={request.id}
          request={request}
          draft={drafts[request.id] ?? storedDraft(request)}
          session={session}
          note={note}
          onChange={(draft) => change(request.id, draft)}
        />
      ))}
      {levels.map((request) =>
        request.level_change ? (
          <LevelSide
            key={request.id}
            request={request}
            change={request.level_change}
            remembered={data.signature}
            providerName={data.provider_name}
            session={session}
            note={note}
          />
        ) : null,
      )}
      {waiting.length > 0 ? (
        <SignAllPanel
          requests={waiting}
          drafts={drafts}
          providerName={data.provider_name}
          remembered={data.signature}
          session={session}
          onSigned={(added) => setSigned((current) => [...current, ...added])}
        />
      ) : null}
      {earlier.length > 0 ? <SignedList title={RESPOND_TEXT.signedSection} requests={earlier} signed={asSigned(earlier)} /> : null}
      {signed.length + waiting.length + levels.length + earlier.length === 0 ? (
        <Panel>
          <EmptyState title={RESPOND_TEXT.nothingOpen} />
        </Panel>
      ) : null}
    </div>
  );
}
