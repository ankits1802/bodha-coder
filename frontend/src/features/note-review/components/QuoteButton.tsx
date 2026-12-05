"use client";

import { HIGHLIGHT_TONES } from "@/components/shared/highlightMarks";
import type { HighlightTone } from "@/lib/highlight";
import { useQuoteFocus } from "../quoteFocus";
import { REVIEW_TEXT } from "../strings";

interface QuoteButtonProps {
  quote: string;
  tone?: HighlightTone | null;
}

export function QuoteButton({ quote, tone = null }: QuoteButtonProps) {
  const focus = useQuoteFocus();
  const quoted = `“${quote}”`;
  const text = tone ? <mark className={`text-label ${HIGHLIGHT_TONES[tone]}`}>{quoted}</mark> : quoted;
  if (!focus) return <span className="text-footnote text-secondary">{text}</span>;
  return (
    <button
      type="button"
      aria-label={`${REVIEW_TEXT.level.showQuote}: ${quoted}`}
      aria-pressed={focus.focused === quote}
      onClick={() => focus.focus(quote)}
      className="cursor-pointer border-0 bg-transparent p-0 text-left text-footnote text-secondary underline decoration-dotted underline-offset-2 hover:text-label aria-pressed:text-label"
    >
      {text}
    </button>
  );
}

export function QuoteList({ quotes, tone = null }: { quotes: string[]; tone?: HighlightTone | null }) {
  if (quotes.length === 0) return null;
  return (
    <ul className="m-0 flex list-none flex-col gap-1 p-0">
      {quotes.map((quote) => (
        <li key={quote}>
          <QuoteButton quote={quote} tone={tone} />
        </li>
      ))}
    </ul>
  );
}
