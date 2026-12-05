"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { HighlightedText, type MarkHandler } from "@/components/shared/HighlightedText";
import { Panel } from "@/components/ui/Panel";
import type { Finding, NoteText } from "@/lib/api/types";
import { formatInstantDay } from "@/lib/format";
import type { Mark } from "@/lib/highlight";
import { prefersReducedMotion } from "@/lib/media";
import { marksFor } from "../findings";
import type { FocusedQuote } from "../quoteFocus";
import type { ShownEntry } from "../reviewList";
import { REVIEW_TEXT } from "../strings";
import { FindingPeek, peekAt, type Peek } from "./FindingPeek";
import { NoteLegend } from "./NoteLegend";

interface NotePanelProps {
  texts: NoteText[];
  findings: Finding[];
  focused?: FocusedQuote | null;
  shown?: ReadonlyMap<string, ShownEntry>;
  onShow?: (entry: ShownEntry) => void;
}

function TextBlock({ text, marks, onMark }: { text: NoteText; marks: Mark[]; onMark?: MarkHandler }) {
  if (text.source === "document") return <HighlightedText text={text.text} marks={marks} onMark={onMark} />;
  return (
    <div className="rounded-field bg-chip px-4 py-3.5">
      <h3 className="m-0 mb-1 font-sans text-caption font-semibold text-tertiary">
        {REVIEW_TEXT.addendumHeading(formatInstantDay(text.created_at))}
      </h3>
      <HighlightedText text={text.text} marks={marks} onMark={onMark} />
    </div>
  );
}

function useScrollToFocused(focused: FocusedQuote | null | undefined) {
  const article = useRef<HTMLElement>(null);
  useEffect(() => {
    if (!focused) return;
    const mark = article.current?.querySelector("[data-focused]");
    if (!mark || typeof mark.scrollIntoView !== "function") return;
    mark.scrollIntoView({ block: "center", behavior: prefersReducedMotion() ? "auto" : "smooth" });
  }, [focused]);
  return article;
}

export function NotePanel({ texts, findings, focused = null, shown, onShow }: NotePanelProps) {
  const article = useScrollToFocused(focused);
  const [peek, setPeek] = useState<Peek | null>(null);
  const close = useCallback(() => setPeek(null), []);
  const evidence = marksFor(findings, shown ? new Set(shown.keys()) : undefined);
  const marks: Mark[] = focused ? [...evidence, { quote: focused.quote, tone: "ok", focused: true }] : evidence;
  const ordered = [...texts].sort((a, b) => a.revision - b.revision);
  const onMark: MarkHandler | undefined = shown && onShow ? (keys, element) => setPeek(peekAt(keys, element)) : undefined;

  function showEntry(key: string): void {
    const entry = shown?.get(key);
    setPeek(null);
    if (entry && onShow) onShow(entry);
  }

  return (
    <Panel aria-label={REVIEW_TEXT.notePanel} className="min-w-0 flex-[1_1_31rem]" data-usage-step="note">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-hairline px-5 py-3.5">
        <h2 className="m-0 font-sans text-body-lg font-semibold">{REVIEW_TEXT.notePanel}</h2>
        <NoteLegend />
      </div>
      <article ref={article} className="flex flex-col gap-5 px-6.5 pt-5.5 pb-7 text-body-lg leading-relaxed">
        {ordered.length === 0 ? <p className="m-0 text-secondary">{REVIEW_TEXT.noText}</p> : null}
        {ordered.map((text) => (
          <TextBlock key={text.revision} text={text} marks={marks} onMark={onMark} />
        ))}
      </article>
      <FindingPeek peek={peek} findings={findings} onShow={showEntry} onClose={close} />
    </Panel>
  );
}
