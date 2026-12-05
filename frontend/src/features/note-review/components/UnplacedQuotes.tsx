import { TextButton } from "@/components/ui/TextButton";
import { REVIEW_TEXT } from "../strings";

interface UnplacedQuotesProps {
  quotes: readonly string[];
  onQuote: (quote: string) => void;
}

export function UnplacedQuotes({ quotes, onQuote }: UnplacedQuotesProps) {
  if (quotes.length === 0) return null;
  const heading = REVIEW_TEXT.pdf.unplaced(quotes.length);
  return (
    <section aria-label={heading} className="flex flex-col gap-1.5 border-b border-hairline px-5 py-2.5 text-subhead">
      <p className="m-0 text-secondary">{heading}</p>
      <ul className="m-0 flex list-none flex-col gap-1 p-0">
        {quotes.map((quote) => (
          <li key={quote} className="min-w-0">
            <TextButton className="max-w-full truncate text-left" onClick={() => onQuote(quote)}>
              {quote}
            </TextButton>
          </li>
        ))}
      </ul>
    </section>
  );
}
