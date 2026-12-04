"use client";

import { useEffect, useRef } from "react";
import { HighlightedText } from "@/components/shared/HighlightedText";
import { Panel } from "@/components/ui/Panel";
import type { Finding, NoteText } from "@/lib/api/types";
import { formatInstantDay } from "@/lib/format";
import type { Mark } from "@/lib/highlight";
import { prefersReducedMotion } from "@/lib/media";
import { marksFor } from "../findings";
import type { FocusedQuote } from "../quoteFocus";
import { REVIEW_TEXT } from "../strings";
import { NoteLegend } from "./NoteLegend";

interface NotePanelProps {
  texts: NoteText[];
  findings: Finding[];
  focused?: FocusedQuote | null;
}

function TextBlock({ text, marks }: { text: NoteText; marks: Mark[] }) {
  if (text.source === "document") return <HighlightedText text={text.text} marks={marks} />;
  return (
    <div className="rounded-field bg-chip px-4 py-3.5">
      <h3 className="m-0 mb-1 font-sans text-caption font-semibold text-tertiary">
        {REVIEW_TEXT.addendumHeading(formatInstantDay(text.created_at))}
      </h3>
      <HighlightedText text={text.text} marks={marks} />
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

export function NotePanel({ texts, findings, focused = null }: NotePanelProps) {
  const article = useScrollToFocused(focused);
  const evidence = marksFor(findings);
  const marks: Mark[] = focused ? [...evidence, { quote: focused.quote, tone: "ok", focused: true }] : evidence;
  const ordered = [...texts].sort((a, b) => a.revision - b.revision);
  return (
    <Panel aria-label={REVIEW_TEXT.notePanel} className="min-w-0 flex-[1_1_31rem]" data-usage-step="note">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-hairline px-5 py-3.5">
        <h2 className="m-0 font-sans text-body-lg font-semibold">{REVIEW_TEXT.notePanel}</h2>
        <NoteLegend />
      </div>
      <article ref={article} className="flex flex-col gap-5 px-6.5 pt-5.5 pb-7 text-body-lg leading-relaxed">
        {ordered.length === 0 ? <p className="m-0 text-secondary">{REVIEW_TEXT.noText}</p> : null}
        {ordered.map((text) => (
          <TextBlock key={text.revision} text={text} marks={marks} />
        ))}
      </article>
    </Panel>
  );
}
