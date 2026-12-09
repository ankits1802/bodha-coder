import { foldedWords, type FoldedWord, type Span } from "@/lib/highlight";

export const MIN_PART_WORDS = 4;
export const MIN_PART_SHARE = 0.4;

export interface WordIndex {
  words: readonly FoldedWord[];
  places: ReadonlyMap<string, readonly number[]>;
}

interface Run {
  quote: number;
  text: number;
  length: number;
}

export function wordIndex(text: string): WordIndex {
  const words = foldedWords(text);
  const places = new Map<string, number[]>();
  words.forEach(({ word }, index) => {
    const known = places.get(word);
    if (known) known.push(index);
    else places.set(word, [index]);
  });
  return { words, places };
}

function startsRun(quote: readonly string[], words: readonly FoldedWord[], at: number, from: number): boolean {
  return at === 0 || from === 0 || words[from - 1]?.word !== quote[at - 1];
}

function runLength(quote: readonly string[], words: readonly FoldedWord[], at: number, from: number): number {
  let length = 1;
  while (at + length < quote.length && words[from + length]?.word === quote[at + length]) length += 1;
  return length;
}

function runsOf(quote: readonly string[], index: WordIndex): Run[] {
  const runs: Run[] = [];
  quote.forEach((word, at) => {
    for (const from of index.places.get(word) ?? []) {
      const length = startsRun(quote, index.words, at, from) ? runLength(quote, index.words, at, from) : 0;
      if (length >= MIN_PART_WORDS) runs.push({ quote: at, text: from, length });
    }
  });
  return runs;
}

function freeStretches(run: Run, free: readonly boolean[]): Run[] {
  const stretches: Run[] = [];
  let start = -1;
  for (let at = run.quote; at <= run.quote + run.length; at += 1) {
    const open = at < run.quote + run.length && free[at] === true;
    if (open && start < 0) start = at;
    if (open || start < 0) continue;
    stretches.push({ quote: start, text: run.text + start - run.quote, length: at - start });
    start = -1;
  }
  return stretches;
}

function longestFree(runs: readonly Run[], free: readonly boolean[]): Run | null {
  let best: Run | null = null;
  for (const stretch of runs.flatMap((run) => freeStretches(run, free))) {
    if (!best || stretch.length > best.length) best = stretch;
  }
  return best;
}

function chosenParts(runs: readonly Run[], size: number): Run[] {
  const free = new Array<boolean>(size).fill(true);
  const chosen: Run[] = [];
  for (let next = longestFree(runs, free); next && next.length >= MIN_PART_WORDS; next = longestFree(runs, free)) {
    chosen.push(next);
    free.fill(false, next.quote, next.quote + next.length);
  }
  const covered = chosen.reduce((sum, part) => sum + part.length, 0);
  return size > 0 && covered / size >= MIN_PART_SHARE ? chosen : [];
}

function placesOf(part: Run, runs: readonly Run[]): number[] {
  const holding = runs.filter((run) => run.quote <= part.quote && run.quote + run.length >= part.quote + part.length);
  return holding.map((run) => run.text + part.quote - run.quote);
}

function spanOf(words: readonly FoldedWord[], from: number, length: number): Span {
  return { start: words[from]?.start ?? 0, end: words[from + length - 1]?.end ?? 0 };
}

export function quoteParts(index: WordIndex, quote: string): Span[] {
  const words = foldedWords(quote).map(({ word }) => word);
  const runs = runsOf(words, index);
  const parts = chosenParts(runs, words.length);
  return parts.flatMap((part) => placesOf(part, runs).map((from) => spanOf(index.words, from, part.length)));
}
