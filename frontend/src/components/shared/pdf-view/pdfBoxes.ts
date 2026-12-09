import type { Span } from "@/lib/highlight";
import type { PageFrame, PageText, PdfTextRun } from "./pdfFile";

export type MeasureText = (text: string, font: string) => number;

interface Piece {
  page: number;
  run: PdfTextRun;
  start: number;
  end: number;
}

export interface Layout {
  text: string;
  pieces: Piece[];
}

export interface PageBox {
  x: number;
  y: number;
  width: number;
  height: number;
}

export interface Box extends PageBox {
  page: number;
}

type Characters = readonly [number, number];

const LINE_BREAK = "\n";
const ASCENT = 0.8;
const DESCENT = 0.2;

export function layoutOf(pages: readonly PageText[]): Layout {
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

function firstPieceEndingAfter(pieces: readonly Piece[], at: number): number {
  let [low, high] = [0, pieces.length];
  while (low < high) {
    const middle = Math.floor((low + high) / 2);
    if ((pieces[middle]?.end ?? 0) <= at) low = middle + 1;
    else high = middle;
  }
  return low;
}

export function boxesOf(span: Span, layout: Layout, pages: readonly PageText[], measure?: MeasureText): Box[] {
  const found: Box[] = [];
  for (let index = firstPieceEndingAfter(layout.pieces, span.start); index < layout.pieces.length; index += 1) {
    const piece = layout.pieces[index];
    if (!piece || piece.start >= span.end) break;
    const characters: Characters = [Math.max(span.start, piece.start) - piece.start, Math.min(span.end, piece.end) - piece.start];
    const frame = pages[piece.page]?.frame;
    const box = frame && characters[0] < characters[1] ? boxOf(piece, frame, characters, measure) : null;
    if (box) found.push(box);
  }
  return lines(found);
}
