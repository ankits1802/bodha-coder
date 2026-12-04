export type HighlightTone = "ok" | "warn" | "bad";

export interface Mark {
  quote: string;
  tone: HighlightTone;
  focused?: boolean;
}

export interface Segment {
  text: string;
  tone: HighlightTone | null;
  focused?: boolean;
}

interface Span {
  start: number;
  end: number;
}

interface Range extends Span {
  tone: HighlightTone;
  focused: boolean;
}

interface FoldedText {
  source: string;
  text: string;
  starts: number[];
  ends: number[];
}

const WORD_CHARACTER = /[\p{L}\p{N}]/u;
const LEADING_MARKS = /^[^\p{L}\p{N}]+/u;
const TRAILING_MARKS = /[^\p{L}\p{N}]+$/u;

function fold(text: string): FoldedText {
  let folded = "";
  const starts: number[] = [];
  const ends: number[] = [];
  let index = 0;
  for (const char of text) {
    const end = index + char.length;
    if (WORD_CHARACTER.test(char)) {
      const lower = char.toLowerCase();
      folded += lower;
      for (let unit = 0; unit < lower.length; unit += 1) {
        starts.push(index);
        ends.push(end);
      }
    } else if (folded.endsWith(" ")) {
      ends[ends.length - 1] = end;
    } else {
      folded += " ";
      starts.push(index);
      ends.push(end);
    }
    index = end;
  }
  return { source: text, text: folded, starts, ends };
}

function widened(span: Span, source: string, lead: string, tail: string): Span {
  const before = lead && span.start >= lead.length && source.slice(span.start - lead.length, span.start) === lead;
  const after = tail && source.slice(span.end, span.end + tail.length) === tail;
  return { start: before ? span.start - lead.length : span.start, end: after ? span.end + tail.length : span.end };
}

function spansOf(note: FoldedText, quote: string): Span[] {
  const trimmed = quote.trim();
  const needle = fold(trimmed).text.trim();
  if (!needle) return [];
  const lead = LEADING_MARKS.exec(trimmed)?.[0] ?? "";
  const tail = TRAILING_MARKS.exec(trimmed)?.[0] ?? "";
  const found: Span[] = [];
  let from = note.text.indexOf(needle);
  while (from >= 0) {
    const span = { start: note.starts[from] ?? 0, end: note.ends[from + needle.length - 1] ?? 0 };
    found.push(widened(span, note.source, lead, tail));
    from = note.text.indexOf(needle, from + needle.length);
  }
  return found;
}

function overlaps(range: Range, kept: Range[]): boolean {
  return kept.some((other) => range.start < other.end && other.start < range.end);
}

function withoutOverlaps(ranges: Range[]): Range[] {
  const ordered = [...ranges].sort(
    (a, b) => Number(b.focused) - Number(a.focused) || a.start - b.start || b.end - a.end,
  );
  const kept: Range[] = [];
  for (const range of ordered) {
    if (!overlaps(range, kept)) kept.push(range);
  }
  return kept.sort((a, b) => a.start - b.start);
}

export function containsQuote(text: string, quote: string): boolean {
  return spansOf(fold(text), quote).length > 0;
}

export function highlightSegments(text: string, marks: Mark[]): Segment[] {
  const note = fold(text);
  const ranges = withoutOverlaps(
    marks.flatMap((mark) => spansOf(note, mark.quote).map((span) => ({ ...span, tone: mark.tone, focused: mark.focused === true }))),
  );
  const segments: Segment[] = [];
  let cursor = 0;
  for (const range of ranges) {
    if (range.start > cursor) segments.push({ text: text.slice(cursor, range.start), tone: null });
    const marked = { text: text.slice(range.start, range.end), tone: range.tone };
    segments.push(range.focused ? { ...marked, focused: true } : marked);
    cursor = range.end;
  }
  if (cursor < text.length) segments.push({ text: text.slice(cursor), tone: null });
  return segments;
}
