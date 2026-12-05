"use client";

import { useEffect, useRef } from "react";
import { HighlightedText } from "@/components/shared/HighlightedText";
import type { MarkHandler } from "@/components/shared/highlightMarks";
import type { NoteText } from "@/lib/api/types";
import { formatInstantDay } from "@/lib/format";
import type { Mark } from "@/lib/highlight";
import { prefersReducedMotion } from "@/lib/media";
import type { FocusedQuote } from "../quoteFocus";
import { REVIEW_TEXT } from "../strings";

interface NoteTextsProps {
  texts: readonly NoteText[];
  marks: Mark[];
  focused: FocusedQuote | null;
  showEmpty: boolean;
  onMark?: MarkHandler;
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

function useScrollToFocused(focused: FocusedQuote | null) {
  const article = useRef<HTMLElement>(null);
  useEffect(() => {
    if (!focused) return;
    const mark = article.current?.querySelector("[data-focused]");
    if (!mark || typeof mark.scrollIntoView !== "function") return;
    mark.scrollIntoView({ block: "center", behavior: prefersReducedMotion() ? "auto" : "smooth" });
  }, [focused]);
  return article;
}

export function NoteTexts({ texts, marks, focused, showEmpty, onMark }: NoteTextsProps) {
  const article = useScrollToFocused(focused);
  if (texts.length === 0 && !showEmpty) return null;
  return (
    <article ref={article} className="flex flex-col gap-5 px-6.5 pt-5.5 pb-7 text-body-lg leading-relaxed">
      {texts.length === 0 ? <p className="m-0 text-secondary">{REVIEW_TEXT.noText}</p> : null}
      {texts.map((text) => (
        <TextBlock key={text.revision} text={text} marks={marks} onMark={onMark} />
      ))}
    </article>
  );
}
