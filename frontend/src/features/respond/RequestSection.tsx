"use client";

import { useId } from "react";
import { Panel } from "@/components/ui/Panel";
import { useAction } from "@/hooks/useAction";
import { getProviderDocument } from "@/lib/api/respond";
import type { ProviderRequest } from "@/lib/api/types";
import { openDocument } from "@/lib/openDocument";
import { AddendumPreview } from "./AddendumPreview";
import { draftFor, type AnswerDraft, type RequestDraft } from "./answers";
import { NotePanel } from "./NotePanel";
import { useDraftAutosave, watchExpiry, type SessionHandle } from "./providerSession";
import { QuestionCard } from "./QuestionCard";
import { RequestHeader } from "./RequestHeader";
import { RESPOND_TEXT } from "./strings";

interface RequestSectionProps {
  request: ProviderRequest;
  draft: RequestDraft;
  session: SessionHandle;
  onChange: (draft: RequestDraft) => void;
}

export function usePdf(session: SessionHandle, requestId: string) {
  return useAction(() => openDocument(() => watchExpiry(getProviderDocument(session.providerToken, requestId), session.onExpired)));
}

export function RequestSection({ request, draft, session, onChange }: RequestSectionProps) {
  const headingId = useId();
  const pdf = usePdf(session, request.id);
  const autosave = useDraftAutosave(session, request, draft);

  function answer(key: string, next: AnswerDraft): void {
    onChange({ ...draft, answers: { ...draft.answers, [key]: next } });
  }

  return (
    <section aria-labelledby={headingId} className="flex flex-col gap-4 border-t border-separator pt-7 first:border-t-0 first:pt-0">
      <RequestHeader request={request} headingId={headingId} pdfPending={pdf.pending} pdfError={pdf.error} onOpenPdf={() => void pdf.run()} />
      <NotePanel request={request} />
      <Panel aria-label={RESPOND_TEXT.questions}>
        {request.questions.map((question, index) => (
          <QuestionCard
            key={question.key}
            number={index + 1}
            question={question}
            draft={draftFor(draft.answers, question.key)}
            onChange={(next) => answer(question.key, next)}
          />
        ))}
      </Panel>
      <AddendumPreview
        preview={autosave.preview}
        wording={draft.wording}
        saveState={autosave.state}
        onWording={(wording) => onChange({ ...draft, wording })}
      />
    </section>
  );
}
