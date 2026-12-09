export type HighlightTone = "ok" | "warn" | "bad";

export interface Mark {
  quote: string;
  tone: HighlightTone;
  focused?: boolean;
  keys?: readonly string[];
}

export interface Segment {
  text: string;
  tone: HighlightTone | null;
  focused?: boolean;
  keys?: string[];
}

export interface Span {
  start: number;
  end: number;
}

interface Range extends Span {
  tone: HighlightTone;
  focused: boolean;
  keys: readonly string[];
}

export interface MarkedRange extends Span {
  tone: HighlightTone;
  focused: boolean;
  keys: string[];
}

export interface FoldedWord {
  word: string;
  start: number;
  end: number;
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
const LINE_HYPHEN = /^-[ \t]*\r?\n[ \t]*(?=[\p{L}\p{N}])/u;
const LINE_HYPHEN_REACH = 64;
const COMBINING_MARKS = /\p{M}+/uy;
const ASCII_END = 0x80;

function lineHyphen(text: string, index: number, folded: string): number {
  if (text[index] !== "-" || folded === "" || folded.endsWith(" ")) return 0;
  return LINE_HYPHEN.exec(text.slice(index, index + LINE_HYPHEN_REACH))?.[0].length ?? 0;
}

function unitEnd(text: string, index: number): number {
  const end = index + String.fromCodePoint(text.codePointAt(index) ?? 0).length;
  COMBINING_MARKS.lastIndex = end;
  return COMBINING_MARKS.test(text) ? COMBINING_MARKS.lastIndex : end;
}

function compatible(unit: string): string {
  return unit.length === 1 && unit.charCodeAt(0) < ASCII_END ? unit : unit.normalize("NFKC");
}

function append(folded: FoldedText, char: string, start: number, end: number): void {
  if (WORD_CHARACTER.test(char)) {
    const lower = char.toLowerCase();
    folded.text += lower;
    for (let unit = 0; unit < lower.length; unit += 1) {
      folded.starts.push(start);
      folded.ends.push(end);
    }
  } else if (folded.text.endsWith(" ")) {
    folded.ends[folded.ends.length - 1] = end;
  } else {
    folded.text += " ";
    folded.starts.push(start);
    folded.ends.push(end);
  }
}

function fold(text: string): FoldedText {
  const folded: FoldedText = { source: text, text: "", starts: [], ends: [] };
  let index = 0;
  while (index < text.length) {
    const joined = lineHyphen(text, index, folded.text);
    if (joined > 0) {
      index += joined;
      continue;
    }
    const end = unitEnd(text, index);
    for (const char of compatible(text.slice(index, end))) append(folded, char, index, end);
    index = end;
  }
  return folded;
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

export function quoteSpans(text: string): (quote: string) => Span[] {
  const note = fold(text);
  return (quote) => spansOf(note, quote);
}

export function foldedWords(text: string): FoldedWord[] {
  const folded = fold(text);
  const words: FoldedWord[] = [];
  let from = 0;
  while (from < folded.text.length) {
    const space = folded.text.indexOf(" ", from);
    const to = space < 0 ? folded.text.length : space;
    if (to > from) words.push({ word: folded.text.slice(from, to), start: folded.starts[from] ?? 0, end: folded.ends[to - 1] ?? 0 });
    from = to + 1;
  }
  return words;
}

export function quoteFinder(text: string): (quote: string) => boolean {
  const spans = quoteSpans(text);
  return (quote) => spans(quote).length > 0;
}

export function containsQuote(text: string, quote: string): boolean {
  return quoteFinder(text)(quote);
}

function keysAt(range: Range, all: Range[]): string[] {
  return [...new Set(all.filter((other) => other.start < range.end && range.start < other.end).flatMap((other) => other.keys))];
}

export function markedRangesFrom(find: (quote: string) => readonly Span[], marks: readonly Mark[]): MarkedRange[] {
  const all = marks.flatMap((mark) =>
    find(mark.quote).map((span) => ({ start: span.start, end: span.end, tone: mark.tone, focused: mark.focused === true, keys: mark.keys ?? [] })),
  );
  return withoutOverlaps(all).map((range) => ({ ...range, keys: keysAt(range, all) }));
}

export function markedRanges(text: string, marks: readonly Mark[]): MarkedRange[] {
  return markedRangesFrom(quoteSpans(text), marks);
}

function markedSegment(text: string, range: MarkedRange): Segment {
  const marked: Segment = { text: text.slice(range.start, range.end), tone: range.tone };
  return { ...marked, ...(range.focused ? { focused: true } : {}), ...(range.keys.length > 0 ? { keys: range.keys } : {}) };
}

export function highlightSegments(text: string, marks: Mark[]): Segment[] {
  const segments: Segment[] = [];
  let cursor = 0;
  for (const range of markedRanges(text, marks)) {
    if (range.start > cursor) segments.push({ text: text.slice(cursor, range.start), tone: null });
    segments.push(markedSegment(text, range));
    cursor = range.end;
  }
  if (cursor < text.length) segments.push({ text: text.slice(cursor), tone: null });
  return segments;
}
