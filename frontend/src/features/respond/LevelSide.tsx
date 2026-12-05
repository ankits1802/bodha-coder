"use client";

import { useId, useState } from "react";
import { Panel } from "@/components/ui/Panel";
import { useAction } from "@/hooks/useAction";
import { answerLevelChange } from "@/lib/api/respond";
import type { LevelChangeBody, LevelChangeResult, LevelChangeView, ProviderRequest, SignatureView } from "@/lib/api/types";
import { LevelChangeForm, type LevelReply } from "./LevelChangeForm";
import { NotePanel } from "./NotePanel";
import { watchExpiry, type SessionHandle } from "./providerSession";
import { RequestHeader } from "./RequestHeader";
import { usePdf } from "./RequestSection";
import { RESPOND_TEXT } from "./strings";
import type { ProviderSigning } from "./useProviderSigning";

interface LevelSideProps {
  request: ProviderRequest;
  change: LevelChangeView;
  remembered: SignatureView | null;
  providerName: string;
  session: SessionHandle;
}

function Answered({ result }: { result: LevelChangeResult }) {
  return (
    <Panel role="status" className="flex flex-col items-center gap-3 px-7 py-9 text-center">
      <h3 className="m-0 font-sans text-title3 font-semibold tracking-headline">
        {RESPOND_TEXT.levelDone[result.answer]}
      </h3>
    </Panel>
  );
}

export function LevelSide({ request, change, remembered, providerName, session }: LevelSideProps) {
  const headingId = useId();
  const pdf = usePdf(session, request.id);
  const send = useAction(async (reply: LevelReply, signing: ProviderSigning) => {
    const choice = await watchExpiry(signing.choose(session.providerToken), session.onExpired);
    const body: LevelChangeBody = { ...reply, ...choice, request_id: request.id };
    return watchExpiry(answerLevelChange(session.providerToken, body), session.onExpired);
  });
  const [result, setResult] = useState<LevelChangeResult | null>(null);

  async function submit(reply: LevelReply, signing: ProviderSigning): Promise<void> {
    const outcome = await send.run(reply, signing);
    if (!outcome.ok) return;
    setResult(outcome.value);
    if (outcome.value.answer === "addendum") session.reload();
  }

  return (
    <section aria-labelledby={headingId} className="flex flex-col gap-4 border-t border-separator pt-7 first:border-t-0 first:pt-0">
      <RequestHeader request={request} headingId={headingId} pdfPending={pdf.pending} pdfError={pdf.error} onOpenPdf={() => void pdf.run()} />
      <NotePanel request={request} />
      {result ? (
        <Answered result={result} />
      ) : (
        <LevelChangeForm
          change={change}
          attestation={request.attestation}
          pending={send.pending}
          error={send.error}
          remembered={remembered}
          providerName={providerName}
          onSend={(reply, signing) => void submit(reply, signing)}
        />
      )}
    </section>
  );
}
