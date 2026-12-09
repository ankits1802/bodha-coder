import { markedRangesFrom, type HighlightTone, type Mark, type MarkedRange, type Span } from "@/lib/highlight";
import { boxesOf, layoutOf, type Box, type MeasureText } from "./pdfBoxes";
import type { PageFrame, PageText } from "./pdfFile";
import { heldBySources, pdfQuotes, type PdfQuotes } from "./pdfQuotes";

export const MIN_TEXT_LAYER_CHARS = 100;

export interface MarkBox {
  key: string;
  highlight: number;
  first: boolean;
  part: boolean;
  text: string;
  tone: HighlightTone;
  focused: boolean;
  keys: string[];
  left: number;
  top: number;
  width: number;
  height: number;
}

export interface QuotePlacement {
  unplaced: string[];
  partial: string[];
}

interface PlacedRange extends MarkedRange {
  part: boolean;
}

const SPACES = /\s+/g;

function fraction(value: number, whole: number): number {
  return Math.min(1, Math.max(0, value / whole));
}

function markBox(box: Box, frame: PageFrame, range: PlacedRange, text: string): Omit<MarkBox, "key" | "highlight" | "first"> {
  const left = fraction(box.x, frame.width);
  const top = fraction(box.y, frame.height);
  const width = fraction(box.x + box.width, frame.width) - left;
  const height = fraction(box.y + box.height, frame.height) - top;
  return { part: range.part, text, tone: range.tone, focused: range.focused, keys: range.keys, left, top, width, height };
}

function overlapping(one: Span, other: Span): boolean {
  return one.start < other.end && other.start < one.end;
}

function partRanges(quotes: PdfQuotes, marks: readonly Mark[], held: (quote: string) => boolean): PlacedRange[] {
  return marks.flatMap((mark) => {
    if (quotes.placed(mark.quote) || !held(mark.quote)) return [];
    const shared = { tone: mark.tone, focused: mark.focused === true, keys: [...(mark.keys ?? [])], part: true };
    return quotes.parts(mark.quote).map((span) => ({ start: span.start, end: span.end, ...shared }));
  });
}

function withParts(whole: readonly MarkedRange[], parts: readonly PlacedRange[]): PlacedRange[] {
  const kept: PlacedRange[] = whole.map((range) => ({ ...range, part: false }));
  const ordered = [...parts].sort((a, b) => Number(b.focused) - Number(a.focused) || a.start - b.start || b.end - a.end);
  for (const part of ordered) {
    const hits = kept.filter((range) => overlapping(range, part));
    if (hits.length === 0) kept.push({ ...part });
    for (const hit of hits) {
      hit.keys = [...new Set([...hit.keys, ...part.keys])];
      hit.focused = hit.focused || part.focused;
    }
  }
  return kept.sort((a, b) => a.start - b.start);
}

export function pdfText(pages: readonly PageText[]): string {
  return layoutOf(pages).text;
}

export function hasTextLayer(pages: readonly PageText[]): boolean {
  return pdfText(pages).trim().length >= MIN_TEXT_LAYER_CHARS;
}

export function placeMarks(pages: readonly PageText[], marks: readonly Mark[], sources: readonly string[], measure?: MeasureText): MarkBox[][] {
  const quotes = pdfQuotes(pages);
  const { layout } = quotes;
  const ranges = withParts(markedRangesFrom(quotes.spans, marks), partRanges(quotes, marks, heldBySources(sources)));
  const placed: MarkBox[][] = pages.map(() => []);
  ranges.forEach((range, highlight) => {
    const text = layout.text.slice(range.start, range.end).replace(SPACES, " ").trim();
    boxesOf(range, layout, pages, measure).forEach((box, index) => {
      const frame = pages[box.page]?.frame;
      if (!frame) return;
      placed[box.page]?.push({ ...markBox(box, frame, range, text), key: `${highlight}-${index}`, highlight, first: index === 0 });
    });
  });
  return placed;
}

export function quotePlacement(pages: readonly PageText[], marks: readonly Mark[], sources: readonly string[]): QuotePlacement {
  const quotes = pdfQuotes(pages);
  const held = heldBySources(sources);
  const missing = [...new Set(marks.map((mark) => mark.quote))].filter((quote) => held(quote) && !quotes.placed(quote));
  return {
    unplaced: missing.filter((quote) => quotes.parts(quote).length === 0),
    partial: missing.filter((quote) => quotes.parts(quote).length > 0),
  };
}
