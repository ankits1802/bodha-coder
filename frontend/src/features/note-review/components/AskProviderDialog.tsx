"use client";

import { useId, useState } from "react";
import { Button } from "@/components/ui/Button";
import { Dialog } from "@/components/ui/Dialog";
import { InlineAlert } from "@/components/ui/InlineAlert";
import { useAction } from "@/hooks/useAction";
import { useCanSendTexts } from "@/hooks/useCanSendTexts";
import { askProvider } from "@/lib/api/notes";
import type { AskBody, Channel, Finding, FixItem, NoteDetail } from "@/lib/api/types";
import { usableChannel } from "@/lib/channels";
import { formatCalendarDay } from "@/lib/format";
import { MAX_WRITTEN, askBody, askKey, heldBack, initialDrafts, initialWritten, isAskValid, questionCount, quoteChoices, type AskDraft } from "../askRequest";
import { useHeldDraft } from "../heldDrafts";
import { REVIEW_TEXT } from "../strings";
import { AskOptions } from "./AskOptions";
import { AskQuestionList } from "./AskQuestionList";
import { WrittenQuestionList } from "./WrittenQuestionList";

interface AskProviderDialogProps {
  detail: NoteDetail;
  questions: Finding[];
  fixes: FixItem[];
  onClose: () => void;
  onSent: (held: boolean) => void;
}

const MAX_QUOTE = 500;

function selectedText(): string {
  const text = window.getSelection()?.toString().replace(/\s+/g, " ").trim() ?? "";
  return text.length <= MAX_QUOTE ? text : "";
}

export function AskProviderDialog({ detail, questions, fixes, onClose, onSent }: AskProviderDialogProps) {
  const words = REVIEW_TEXT.askDialog;
  const { note } = detail;
  const formId = useId();
  const canSendTexts = useCanSendTexts();
  const [askedFor] = useState(() => askKey(note.id, questions, fixes));
  const ask = useHeldDraft<AskDraft>(askedFor, () => ({ drafts: initialDrafts(questions), written: initialWritten(questions, fixes) }));
  const { drafts, written } = ask.value;
  const [channel, setChannel] = useState<Channel>(() => usableChannel(note.provider.channel, canSendTexts));
  const [hold, setHold] = useState(true);
  const [quotes] = useState(() => [...new Set([selectedText(), ...quoteChoices(detail.findings)].filter(Boolean))]);
  const [tried, setTried] = useState(false);
  const send = useAction((body: AskBody) => askProvider(note.id, body));
  const body = askBody(questions, drafts, written, { channel, hold, prefilled: fixes });
  const count = questionCount(body);
  const tooMany = written.length > MAX_WRITTEN;
  const held = heldBack(fixes);

  function addWritten(): void {
    ask.change((current) => ({ ...current, written: [...current.written, { id: crypto.randomUUID(), text: "" }] }));
  }

  async function submit(): Promise<void> {
    setTried(true);
    if (!isAskValid(body)) return;
    if (!(await send.run(body)).ok) return;
    ask.clear();
    onSent(hold);
  }

  const footer = (
    <>
      <Button onClick={onClose}>{words.cancel}</Button>
      <Button type="submit" form={formId} variant="primary" pending={send.pending} disabled={count === 0 || tooMany}>
        {words.send(count)}
      </Button>
    </>
  );

  return (
    <Dialog
      open
      size="lg"
      onClose={onClose}
      title={words.title(note.provider.name)}
      description={words.about(note.patient_name ?? REVIEW_TEXT.patientUnknown, formatCalendarDay(note.service_date, "long"))}
      footer={footer}
    >
      <form
        id={formId}
        className="flex flex-col gap-5.5"
        onSubmit={(event) => {
          event.preventDefault();
          void submit();
        }}
      >
        {questions.length > 0 ? (
          <AskQuestionList
            questions={questions}
            drafts={drafts}
            showErrors={tried}
            onChange={(key, draft) => ask.change((current) => ({ ...current, drafts: { ...current.drafts, [key]: draft } }))}
          />
        ) : null}
        <WrittenQuestionList
          written={written}
          quotes={quotes}
          offset={questions.length}
          showErrors={tried}
          onChange={(next) => ask.change((current) => ({ ...current, written: next }))}
          onAdd={addWritten}
        />
        {held > 0 ? <p className="m-0 ml-1 text-subhead text-secondary">{words.heldBack(held)}</p> : null}
        <AskOptions channel={channel} onChannel={setChannel} canSendTexts={canSendTexts} hold={hold} onHold={setHold} />
        {tooMany ? <InlineAlert tone="warn">{words.tooMany(MAX_WRITTEN)}</InlineAlert> : null}
        {send.error ? <InlineAlert tone="bad">{send.error}</InlineAlert> : null}
      </form>
    </Dialog>
  );
}
