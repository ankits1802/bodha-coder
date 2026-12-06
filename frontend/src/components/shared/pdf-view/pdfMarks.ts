import { markedRanges, quoteFinder, quoteSpans, type HighlightTone, type Mark, type MarkedRange, type Span } from "@/lib/highlight";
import type { PageFrame, PageText, PdfTextRun } from "./pdfFile";

export type MeasureText = (text: string, font: string) => number;

export const MIN_TEXT_LAYER_CHARS = 100;

export interface MarkBox {
  key: string;
  highlight: number;
  first: boolean;
  text: string;
  tone: HighlightTone;
  focused: boolean;
  keys: string[];
  left: number;
  top: number;
  width: number;
  height: number;
}

interface Piece {
  page: number;
  run: PdfTextRun;
  start: number;
  end: number;
}

interface Layout {
  text: string;
  pieces: Piece[];
}

export interface PageBox {
  x: number;
  y: number;
  width: number;
  height: number;
}

interface Box extends PageBox {
  page: number;
}

type Characters = readonly [number, number];

const LINE_BREAK = "\n";
const ASCENT = 0.8;
const DESCENT = 0.2;
const SPACES = /\s+/g;

function layoutOf(pages: readonly PageText[]): Layout {
  let text = "";
  const pieces: Piece[] = [];
  pages.forEach((page, index) => {
    for (const run of page.runs) {
      pieces.push({ page: index, run, start: text.length, end: text.length + run.text.length });
      text += run.endsLine ? `${run.text}${LINE_BREAK}` : run.text;
    }
    text += LINE_BREAK;
  });
  return { text, pieces };
}

function applied(matrix: readonly number[], x: number, y: number): [number, number] {
  const [a = 1, b = 0, c = 0, d = 1, e = 0, f = 0] = matrix;
  return [a * x + c * y + e, b * x + d * y + f];
}

function evenOffsets(run: PdfTextRun, characters: Characters): [number, number] {
  const advance = run.width / run.text.length;
  return [characters[0] * advance, characters[1] * advance];
}

function offsetsOf(run: PdfTextRun, characters: Characters, measure?: MeasureText): [number, number] {
  const whole = measure?.(run.text, run.font) ?? 0;
  if (!measure || !(whole > 0)) return evenOffsets(run, characters);
  const at = (index: number) => (run.width * measure(run.text.slice(0, index), run.font)) / whole;
  return [at(characters[0]), at(characters[1])];
}

function boxOf(piece: Piece, frame: PageFrame, characters: Characters, measure?: MeasureText): Box | null {
  const { run } = piece;
  const [a = 1, b = 0, c = 0, d = 1, e = 0, f = 0] = run.transform;
  const forward = Math.hypot(a, b);
  const up = Math.hypot(c, d);
  const size = run.height > 0 ? run.height : up;
  if (forward === 0 || size <= 0 || run.width <= 0 || run.text.length === 0) return null;
  const [ux, uy] = [a / forward, b / forward];
  const [vx, vy] = up > 0 ? [c / up, d / up] : [-uy, ux];
  const corners = offsetsOf(run, characters, measure).flatMap((x) =>
    [-DESCENT, ASCENT].map((y) => applied(frame.transform, e + ux * x + vx * y * size, f + uy * x + vy * y * size)),
  );
  const xs = corners.map(([x]) => x);
  const ys = corners.map(([, y]) => y);
  const [left, top] = [Math.min(...xs), Math.min(...ys)];
  return { page: piece.page, x: left, y: top, width: Math.max(...xs) - left, height: Math.max(...ys) - top };
}

export function runOverBox(text: string, box: PageBox, endsLine: boolean): PdfTextRun {
  const transform = [1, 0, 0, 1, box.x, box.y + DESCENT * box.height];
  return { text, transform, width: box.width, height: box.height, font: "", endsLine };
}

function sameLine(last: Box, next: Box): boolean {
  if (last.page !== next.page) return false;
  const overlap = Math.min(last.y + last.height, next.y + next.height) - Math.max(last.y, next.y);
  const gap = next.x - (last.x + last.width);
  return overlap > Math.min(last.height, next.height) / 2 && gap < Math.max(last.height, next.height);
}

function joined(last: Box, next: Box): Box {
  const [x, y] = [Math.min(last.x, next.x), Math.min(last.y, next.y)];
  const right = Math.max(last.x + last.width, next.x + next.width);
  const bottom = Math.max(last.y + last.height, next.y + next.height);
  return { page: last.page, x, y, width: right - x, height: bottom - y };
}

function lines(boxes: Box[]): Box[] {
  const kept: Box[] = [];
  for (const box of boxes) {
    const last = kept.at(-1);
    if (last && sameLine(last, box)) kept[kept.length - 1] = joined(last, box);
    else kept.push(box);
  }
  return kept;
}

function boxesOf(span: Span, layout: Layout, pages: readonly PageText[], measure?: MeasureText): Box[] {
  const found = layout.pieces.flatMap((piece) => {
    const from = Math.max(span.start, piece.start) - piece.start;
    const to = Math.min(span.end, piece.end) - piece.start;
    const frame = pages[piece.page]?.frame;
    const box = frame && from < to ? boxOf(piece, frame, [from, to], measure) : null;
    return box ? [box] : [];
  });
  return lines(found);
}

function fraction(value: number, whole: number): number {
  return Math.min(1, Math.max(0, value / whole));
}

function markBox(box: Box, frame: PageFrame, range: MarkedRange, text: string): Omit<MarkBox, "key" | "highlight" | "first"> {
  const left = fraction(box.x, frame.width);
  const top = fraction(box.y, frame.height);
  const width = fraction(box.x + box.width, frame.width) - left;
  const height = fraction(box.y + box.height, frame.height) - top;
  return { text, tone: range.tone, focused: range.focused, keys: range.keys, left, top, width, height };
}

export function pdfText(pages: readonly PageText[]): string {
  return layoutOf(pages).text;
}

export function hasTextLayer(pages: readonly PageText[]): boolean {
  return pdfText(pages).trim().length >= MIN_TEXT_LAYER_CHARS;
}

export function placeMarks(pages: readonly PageText[], marks: readonly Mark[], measure?: MeasureText): MarkBox[][] {
  const layout = layoutOf(pages);
  const placed: MarkBox[][] = pages.map(() => []);
  markedRanges(layout.text, marks).forEach((range, highlight) => {
    const text = layout.text.slice(range.start, range.end).replace(SPACES, " ").trim();
    boxesOf(range, layout, pages, measure).forEach((box, index) => {
      const frame = pages[box.page]?.frame;
      if (!frame) return;
      placed[box.page]?.push({ ...markBox(box, frame, range, text), key: `${highlight}-${index}`, highlight, first: index === 0 });
    });
  });
  return placed;
}

export function unplacedQuotes(pages: readonly PageText[], marks: readonly Mark[], sources: readonly string[]): string[] {
  const layout = layoutOf(pages);
  const onPdf = quoteSpans(layout.text);
  const inSources = sources.map(quoteFinder);
  const placed = (quote: string) => onPdf(quote).some((span) => boxesOf(span, layout, pages).length > 0);
  const quotes = [...new Set(marks.map((mark) => mark.quote))];
  return quotes.filter((quote) => inSources.some((found) => found(quote)) && !placed(quote));
}
