import { quoteFinder, quoteSpans, type Span } from "@/lib/highlight";
import { boxesOf, layoutOf, type Layout } from "./pdfBoxes";
import type { PageText } from "./pdfFile";
import { quoteParts, wordIndex, type WordIndex } from "./quoteParts";

export interface PdfQuotes {
  layout: Layout;
  spans: (quote: string) => Span[];
  placed: (quote: string) => boolean;
  parts: (quote: string) => Span[];
}

type ByQuote<T> = (quote: string) => T;

const pdfIndexes = new WeakMap<readonly PageText[], PdfQuotes>();
const sourceIndexes = new WeakMap<readonly string[], ByQuote<boolean>>();

function rememberedByQuote<T>(compute: ByQuote<T>): ByQuote<T> {
  const known = new Map<string, T>();
  return (quote) => {
    const kept = known.get(quote);
    if (kept !== undefined) return kept;
    const value = compute(quote);
    known.set(quote, value);
    return value;
  };
}

function once<T>(make: () => T): () => T {
  let made: { value: T } | null = null;
  return () => {
    made ??= { value: make() };
    return made.value;
  };
}

function indexOf(pages: readonly PageText[]): PdfQuotes {
  const layout = layoutOf(pages);
  const find = once(() => quoteSpans(layout.text));
  const words = once((): WordIndex => wordIndex(layout.text));
  const draws = (span: Span) => boxesOf(span, layout, pages).length > 0;
  const spans = rememberedByQuote((quote) => find()(quote));
  const placed = rememberedByQuote((quote) => spans(quote).some(draws));
  const parts = rememberedByQuote((quote) => (placed(quote) ? [] : quoteParts(words(), quote).filter(draws)));
  return { layout, spans, placed, parts };
}

export function pdfQuotes(pages: readonly PageText[]): PdfQuotes {
  const known = pdfIndexes.get(pages);
  if (known) return known;
  const made = indexOf(pages);
  pdfIndexes.set(pages, made);
  return made;
}

export function heldBySources(sources: readonly string[]): ByQuote<boolean> {
  const known = sourceIndexes.get(sources);
  if (known) return known;
  const finders = sources.map(quoteFinder);
  const made = rememberedByQuote((quote) => finders.some((found) => found(quote)));
  sourceIndexes.set(sources, made);
  return made;
}
