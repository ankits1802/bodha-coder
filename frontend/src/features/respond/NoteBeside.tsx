"use client";

import { useMemo, useRef, useState } from "react";
import { NotePdfView } from "@/components/shared/note-pdf/NotePdfView";
import { NOTE_PDF_TEXT } from "@/components/shared/note-pdf/strings";
import { useNotePdfFile, useNoteScanWords, type NoteWordsDownload } from "@/components/shared/note-pdf/useNotePdfFile";
import { useNoteView, type NoteView } from "@/components/shared/note-pdf/useNoteView";
import { InlineAlert } from "@/components/ui/InlineAlert";
import { Panel } from "@/components/ui/Panel";
import { SegmentedControl } from "@/components/ui/SegmentedControl";
import { getMyNoteDocumentFile, getMyNoteDocumentWords } from "@/lib/api/myNotes";
import type { ProviderRequest } from "@/lib/api/types";
import type { Mark } from "@/lib/highlight";
import { NoteTextList } from "./NoteTextList";
import { byRevision, DOCUMENT_SOURCE, providerMarks, type NoteRevision } from "./providerNote";
import type { SessionHandle } from "./providerSession";
import { usePdf } from "./RequestSection";
import { RESPOND_TEXT } from "./strings";

interface NoteBesideProps {
  noteId: string;
  requests: ProviderRequest[];
  session: SessionHandle;
}

interface NoteTexts {
  ordered: NoteRevision[];
  sources: string[];
  addenda: NoteRevision[];
  revision: number;
}

const VIEWS = [
  { value: "text" as const, label: NOTE_PDF_TEXT.noteView.text },
  { value: "pdf" as const, label: NOTE_PDF_TEXT.noteView.pdf },
];
const NO_FOCUS_TURN = 0;
const IGNORE = () => undefined;

const scanPages: NoteWordsDownload = async (noteId, signal) => (await getMyNoteDocumentWords(noteId, signal)).pages;

function noteTexts(request: ProviderRequest | undefined): NoteTexts {
  const ordered = byRevision(request?.texts ?? []);
  const documents = ordered.filter((text) => text.source === DOCUMENT_SOURCE);
  const addenda = ordered.filter((text) => text.source !== DOCUMENT_SOURCE);
  return { ordered, sources: documents.map((text) => text.text), addenda, revision: documents.at(-1)?.revision ?? 0 };
}

function withFocus(marks: Mark[], quote: string | null): Mark[] {
  if (quote === null) return marks;
  const tone = marks.find((mark) => mark.quote === quote)?.tone ?? "warn";
  return [...marks, { quote, tone, focused: true }];
}

function scrollToFocused(body: HTMLElement | null): void {
  requestAnimationFrame(() => {
    const mark = body?.querySelector("[data-focused]");
    if (mark && typeof mark.scrollIntoView === "function") mark.scrollIntoView({ block: "center" });
  });
}

function Alerts({ failed, openError }: { failed: boolean; openError: string | null }) {
  if (!failed && !openError) return null;
  return (
    <div className="flex flex-col gap-2 px-5 pt-3.5">
      {failed ? <InlineAlert tone="bad">{NOTE_PDF_TEXT.pdf.failed}</InlineAlert> : null}
      {openError ? <InlineAlert tone="bad">{openError}</InlineAlert> : null}
    </div>
  );
}

export function NoteBeside({ noteId, requests, session }: NoteBesideProps) {
  const body = useRef<HTMLDivElement>(null);
  const choice = useNoteView();
  const [first] = requests;
  const opener = usePdf(session, first?.id ?? "");
  const texts = useMemo(() => noteTexts(first), [first]);
  const marks = useMemo(() => providerMarks(requests), [requests]);
  const [focused, setFocused] = useState<string | null>(null);
  const load = useNotePdfFile(getMyNoteDocumentFile, noteId, texts.revision);
  const loadWords = useNoteScanWords(scanPages, noteId, texts.revision);
  const pdf = choice.view === "pdf";

  function choose(view: NoteView): void {
    setFocused(null);
    choice.choose(view);
  }

  function openQuote(quote: string): void {
    choice.showText();
    setFocused(quote);
    scrollToFocused(body.current);
  }

  return (
    <Panel aria-label={RESPOND_TEXT.yourNote} className="min-w-0 flex-[1_1_31rem]">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-hairline px-5 py-3.5">
        <h2 className="m-0 font-sans text-body-lg font-semibold">{RESPOND_TEXT.yourNote}</h2>
        <SegmentedControl size="sm" label={NOTE_PDF_TEXT.noteView.label} value={choice.view} segments={VIEWS} onChange={choose} />
      </div>
      <div ref={body}>
        <Alerts failed={choice.failed} openError={opener.error} />
        {pdf ? (
          <NotePdfView
            key={`${noteId}-${texts.revision}`}
            load={load}
            loadWords={loadWords}
            marks={marks}
            sources={texts.sources}
            focusTurn={NO_FOCUS_TURN}
            openPending={opener.pending}
            onQuote={openQuote}
            onFocusMissed={IGNORE}
            onOpenPdf={() => void opener.run()}
            onFailed={choice.fail}
          />
        ) : null}
        {pdf && texts.addenda.length === 0 ? null : (
          <article className="flex flex-col gap-5 px-6.5 pt-5.5 pb-7 text-body-lg leading-relaxed">
            <NoteTextList texts={pdf ? texts.addenda : texts.ordered} marks={withFocus(marks, focused)} />
          </article>
        )}
      </div>
    </Panel>
  );
}
