"use client";

import { HIGHLIGHT_TONES } from "@/components/shared/highlightMarks";
import type { HighlightTone } from "@/lib/highlight";
import { useQuoteFocus } from "../quoteFocus";
import { REVIEW_TEXT } from "../strings";

export type QuoteVariant = "inline" | "block";

interface QuoteButtonProps {
  quote: string;
  tone?: HighlightTone | null;
  variant?: QuoteVariant;
}

const LOOKS: Record<QuoteVariant, { button: string; text: string }> = {
  inline: {
    button: "text-footnote text-secondary underline decoration-dotted underline-offset-2 hover:text-label aria-pressed:text-label",
    text: "text-footnote text-secondary",
  },
  block: {
    button: "rounded-chip text-body leading-relaxed text-label hover:underline hover:decoration-dotted hover:underline-offset-4",
    text: "text-body leading-relaxed text-label",
  },
};

export function QuoteButton({ quote, tone = null, variant = "inline" }: QuoteButtonProps) {
  const focus = useQuoteFocus();
  const look = LOOKS[variant];
  const quoted = variant === "inline" ? `“${quote}”` : quote;
  const text = tone ? <mark className={`text-label ${HIGHLIGHT_TONES[tone]}`}>{quoted}</mark> : quoted;
  if (!focus) return <span className={look.text}>{text}</span>;
  return (
    <button
      type="button"
      aria-label={`${REVIEW_TEXT.level.showQuote}: “${quote}”`}
      aria-pressed={focus.focused === quote}
      onClick={() => focus.focus(quote)}
      className={`cursor-pointer border-0 bg-transparent p-0 text-left ${look.button}`}
    >
      {text}
    </button>
  );
}

export function QuoteList({ quotes, tone = null, variant = "inline" }: { quotes: string[]; tone?: HighlightTone | null; variant?: QuoteVariant }) {
  const distinct = [...new Set(quotes)];
  if (distinct.length === 0) return null;
  return (
    <ul className={`m-0 flex list-none flex-col p-0 ${variant === "block" ? "gap-2.5" : "gap-1"}`}>
      {distinct.map((quote) => (
        <li key={quote}>
          <QuoteButton quote={quote} tone={tone} variant={variant} />
        </li>
      ))}
    </ul>
  );
}
