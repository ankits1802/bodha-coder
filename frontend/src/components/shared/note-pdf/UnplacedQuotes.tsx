"use client";

import { useId, useState } from "react";
import { TextButton } from "@/components/ui/TextButton";
import { NOTE_PDF_TEXT } from "./strings";

interface UnplacedQuotesProps {
  quotes: readonly string[];
  partial: number;
  onQuote: (quote: string) => void;
}

export const FIRST_UNPLACED = 3;

export function UnplacedQuotes({ quotes, partial, onQuote }: UnplacedQuotesProps) {
  const [all, setAll] = useState(false);
  const list = useId();
  if (quotes.length === 0) return null;
  const heading = NOTE_PDF_TEXT.pdf.unplaced(quotes.length, partial);
  const folds = quotes.length > FIRST_UNPLACED;
  const listed = all || !folds ? quotes : quotes.slice(0, FIRST_UNPLACED);
  return (
    <section aria-label={heading} className="flex flex-col gap-1.5 border-b border-hairline px-5 py-2.5 text-subhead">
      <p className="m-0 text-secondary">{heading}</p>
      <ul id={list} className={`m-0 flex list-none flex-col gap-1 p-0 ${all ? "max-h-48 overflow-y-auto" : ""}`}>
        {listed.map((quote) => (
          <li key={quote} className="min-w-0">
            <TextButton className="max-w-full truncate text-left" onClick={() => onQuote(quote)}>
              {quote}
            </TextButton>
          </li>
        ))}
      </ul>
      {folds ? (
        <TextButton className="self-start" aria-expanded={all} aria-controls={list} onClick={() => setAll(!all)}>
          {all ? NOTE_PDF_TEXT.pdf.showFewer : NOTE_PDF_TEXT.pdf.showAll(quotes.length)}
        </TextButton>
      ) : null}
    </section>
  );
}
