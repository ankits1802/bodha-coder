"use client";

import { useCallback, useMemo, useRef, useState } from "react";
import type { MarkHandler } from "@/components/shared/highlightMarks";
import { NotePdfView } from "@/components/shared/note-pdf/NotePdfView";
import { NOTE_PDF_TEXT } from "@/components/shared/note-pdf/strings";
import { useNotePdfFile, useNoteScanWords, type NoteWordsDownload } from "@/components/shared/note-pdf/useNotePdfFile";
import { useNoteView, type NoteView } from "@/components/shared/note-pdf/useNoteView";
import { InlineAlert } from "@/components/ui/InlineAlert";
import { SegmentedControl } from "@/components/ui/SegmentedControl";
import { getNoteDocumentFile, getNoteDocumentWords } from "@/lib/api/notes";
import type { Finding, NoteText } from "@/lib/api/types";
import { containsQuote, type Mark } from "@/lib/highlight";
import { marksFor } from "../findings";
import { useQuoteFocus, type FocusedQuote } from "../quoteFocus";
import type { ShownEntry } from "../reviewTabs";
import { REVIEW_TEXT } from "../strings";
import { FindingPeek, peekAt, type Peek } from "./FindingPeek";
import { NoteLegend } from "./NoteLegend";
import { NoteTexts } from "./NoteTexts";

const scanPages: NoteWordsDownload = async (noteId, signal) => (await getNoteDocumentWords(noteId, signal)).pages;

export interface NotePdf {
  noteId: string;
  openPending: boolean;
  onOpen: () => void;
}

interface NotePanelProps {
  texts: NoteText[];
  findings: Finding[];
  pdf?: NotePdf;
  focused?: FocusedQuote | null;
  shown?: ReadonlyMap<string, ShownEntry>;
  onShow?: (entry: ShownEntry) => void;
}

const VIEWS = [
  { value: "text" as const, label: NOTE_PDF_TEXT.noteView.text },
  { value: "pdf" as const, label: NOTE_PDF_TEXT.noteView.pdf },
];
const FOCUSED_OPENER = "[data-focused] [role='button'], [data-focused][role='button']";
const PANEL = "flex min-w-0 flex-col border-hairline bg-muted-panel lg:min-h-0 lg:flex-[1_1_0] lg:border-r";
const BODY =
  "min-w-0 focus-visible:outline-offset-[-2px] lg:min-h-0 lg:flex-1 lg:overflow-y-auto lg:overscroll-contain lg:[container-type:size] lg:[&_[data-pdf-pages]]:max-h-[calc(100cqh-3.25rem)]";

function focusMarkIn(body: HTMLElement | null): void {
  requestAnimationFrame(() => body?.querySelector<HTMLElement>(FOCUSED_OPENER)?.focus());
}

function useNoteMarks(findings: Finding[], shown: ReadonlyMap<string, ShownEntry> | undefined, focused: FocusedQuote | null): Mark[] {
  return useMemo<Mark[]>(() => {
    const evidence = marksFor(findings, shown ? new Set(shown.keys()) : undefined);
    return focused ? [...evidence, { quote: focused.quote, tone: "ok", focused: true }] : evidence;
  }, [findings, shown, focused]);
}

export function NotePanel({ texts, findings, pdf, focused = null, shown, onShow }: NotePanelProps) {
  const body = useRef<HTMLDivElement>(null);
  const [peek, setPeek] = useState<Peek | null>(null);
  const close = useCallback(() => setPeek(null), []);
  const choice = useNoteView();
  const quotes = useQuoteFocus();
  const marks = useNoteMarks(findings, shown, focused);
  const ordered = useMemo(() => [...texts].sort((a, b) => a.revision - b.revision), [texts]);
  const sources = useMemo(() => ordered.filter((text) => text.source === "document").map((text) => text.text), [ordered]);
  const addenda = useMemo(() => ordered.filter((text) => text.source === "addendum"), [ordered]);
  const revision = ordered.findLast((text) => text.source === "document")?.revision ?? 0;
  const loadPdf = useNotePdfFile(getNoteDocumentFile, pdf?.noteId ?? "", revision);
  const loadWords = useNoteScanWords(scanPages, pdf?.noteId ?? "", revision);
  const onMark: MarkHandler | undefined = shown && onShow ? (keys, element, opener) => setPeek(peekAt(keys, element, opener)) : undefined;
  const view: NoteView = pdf ? choice.view : "text";

  function showEntry(key: string): void {
    const entry = shown?.get(key);
    setPeek(null);
    if (entry && onShow) onShow(entry);
  }

  function openQuote(quote: string): void {
    choice.showText();
    quotes?.focus(quote);
    focusMarkIn(body.current);
  }

  function openMissedFocus(): void {
    const quote = focused?.quote;
    if (!quote || addenda.some((text) => containsQuote(text.text, quote)) || !sources.some((text) => containsQuote(text, quote))) return;
    openQuote(quote);
  }

  return (
    <section aria-label={REVIEW_TEXT.notePanel} className={PANEL} data-usage-step="note">
      <div className="flex flex-none flex-wrap items-center justify-between gap-3 px-4 py-3 sm:px-6">
        <h2 className="m-0 font-sans text-body-lg font-semibold">{REVIEW_TEXT.notePanel}</h2>
        <div className="flex flex-wrap items-center gap-3.5">
          <NoteLegend />
          {pdf ? <SegmentedControl size="sm" label={NOTE_PDF_TEXT.noteView.label} value={view} segments={VIEWS} onChange={choice.choose} /> : null}
        </div>
      </div>
      <div ref={body} tabIndex={0} className={BODY}>
        {choice.failed ? (
          <div className="px-5 pt-3.5">
            <InlineAlert tone="bad">{NOTE_PDF_TEXT.pdf.failed}</InlineAlert>
          </div>
        ) : null}
        {pdf && view === "pdf" ? (
          <NotePdfView
            key={`${pdf.noteId}-${revision}`}
            load={loadPdf}
            loadWords={loadWords}
            marks={marks}
            sources={sources}
            focusTurn={focused?.turn ?? 0}
            openPending={pdf.openPending}
            onMark={onMark}
            onQuote={openQuote}
            onFocusMissed={openMissedFocus}
            onOpenPdf={pdf.onOpen}
            onFailed={choice.fail}
          />
        ) : null}
        <NoteTexts
          texts={view === "pdf" ? addenda : ordered}
          marks={marks}
          focused={focused}
          showEmpty={view === "text"}
          onMark={onMark}
        />
      </div>
      <FindingPeek peek={peek} findings={findings} onShow={showEntry} onClose={close} />
    </section>
  );
}
