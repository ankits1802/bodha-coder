import type { ProposedNote, SourceDetail } from "@/lib/api/types";

export type NotePages = readonly (readonly number[])[];

const byNumber = (one: number, other: number) => one - other;

function ordered(notes: NotePages): number[][] {
  return notes
    .filter((pages) => pages.length > 0)
    .map((pages) => [...pages].sort(byNumber))
    .sort((one, other) => (one[0] ?? 0) - (other[0] ?? 0));
}

export function everyPage(count: number): number[] {
  return Array.from({ length: count }, (_, index) => index + 1);
}

export function startingNotes(source: Pick<SourceDetail, "pages" | "proposed" | "chosen">): number[][] {
  if (source.chosen.length > 0) return ordered(source.chosen);
  if (source.proposed.length > 0) return ordered(source.proposed.map((note) => note.pages));
  return [everyPage(source.pages)];
}

export function leftOutPages(notes: NotePages, count: number): number[] {
  const used = new Set(notes.flat());
  return everyPage(count).filter((page) => !used.has(page));
}

export function noteHolding(notes: NotePages, page: number): number {
  return notes.findIndex((pages) => pages.includes(page));
}

export function cutBefore(notes: NotePages, page: number): number[][] {
  return ordered(notes.flatMap((pages) => (pages.includes(page) ? [pages.filter((item) => item < page), pages.filter((item) => item >= page)] : [pages])));
}

export function joinWithPrevious(notes: NotePages, index: number): number[][] {
  const joined = notes[index];
  if (index === 0 || !joined) return ordered(notes);
  return ordered(notes.flatMap((pages, at) => (at === index ? [] : [at === index - 1 ? [...pages, ...joined] : pages])));
}

export function movePage(notes: NotePages, page: number, target: number | null): number[][] {
  return ordered(notes.map((pages, index) => (index === target ? [...pages.filter((item) => item !== page), page] : pages.filter((item) => item !== page))));
}

export function pageAsNote(notes: NotePages, page: number): number[][] {
  return ordered([...notes.map((pages) => pages.filter((item) => item !== page)), [page]]);
}

export function nearestNotes(notes: NotePages, page: number): number[] {
  const own = noteHolding(notes, page);
  const others = notes.map((pages, index) => ({ index, start: pages[0] ?? 0 })).filter((note) => note.index !== own);
  const before = others.findLast((note) => note.start < page);
  const after = others.find((note) => note.start > page);
  return [before, after].flatMap((note) => (note ? [note.index] : []));
}

export function readAs(pages: readonly number[], proposed: readonly ProposedNote[]): ProposedNote | null {
  return proposed.find((note) => note.pages[0] !== undefined && pages.includes(note.pages[0])) ?? null;
}

export function pageRuns(pages: readonly number[]): string {
  const runs: [number, number][] = [];
  for (const page of [...pages].sort(byNumber)) {
    const last = runs.at(-1);
    if (last && last[1] === page - 1) last[1] = page;
    else runs.push([page, page]);
  }
  return runs.map(([from, to]) => (from === to ? String(from) : `${from}–${to}`)).join(", ");
}
