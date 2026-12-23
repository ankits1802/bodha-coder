"use client";

import { useState } from "react";
import type { SourceDetail } from "@/lib/api/types";
import { pageRuns } from "@/lib/pageRuns";
import { cutBefore, joinWithPrevious, leftOutPages, movePage, noteHolding, pageAsNote, startingNotes } from "./splitPages";
import { SPLIT_TEXT } from "./strings";

const words = SPLIT_TEXT.said;

export interface SplitEditor {
  notes: number[][];
  leftOut: number[];
  changed: boolean;
  said: string;
  touched: number | null;
  startAt: (page: number) => void;
  join: (index: number) => void;
  move: (page: number, target: number) => void;
  ownNote: (page: number) => void;
  leaveOut: (pages: readonly number[]) => void;
}

export function useSplitEditor(source: SourceDetail): SplitEditor {
  const [starting] = useState(() => startingNotes(source));
  const [notes, setNotes] = useState(starting);
  const [said, setSaid] = useState("");
  const [touched, setTouched] = useState<number | null>(null);

  function change(next: number[][], message: string, page: number | null): void {
    setNotes(next);
    setTouched(page);
    setSaid(message);
  }

  function started(next: number[][], page: number): void {
    change(next, words.started(noteHolding(next, page) + 1, page), page);
  }

  function move(page: number, target: number): void {
    const next = movePage(notes, page, target);
    change(next, words.moved(page, noteHolding(next, page) + 1), page);
  }

  function leaveOut(pages: readonly number[]): void {
    change(pages.reduce<number[][]>((kept, page) => movePage(kept, page, null), notes), words.leftOut(pageRuns(pages)), pages[0] ?? null);
  }

  return {
    notes,
    leftOut: leftOutPages(notes, source.pages),
    changed: JSON.stringify(notes) !== JSON.stringify(starting),
    said,
    touched,
    startAt: (page) => started(cutBefore(notes, page), page),
    join: (index) => change(joinWithPrevious(notes, index), words.joined(index), notes[index]?.[0] ?? null),
    move,
    ownNote: (page) => started(pageAsNote(notes, page), page),
    leaveOut,
  };
}
