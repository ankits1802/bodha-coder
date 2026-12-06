"use client";

import { useCallback, useRef, type RefObject } from "react";
import type { LoadScanWords, ScanPage } from "@/components/shared/pdf-view/pdfFile";
import type { LoadPdf } from "@/components/shared/pdf-view/usePdfDocument";

export type NotePdfDownload = (noteId: string, signal: AbortSignal) => Promise<ArrayBuffer>;
export type NoteWordsDownload = (noteId: string, signal: AbortSignal) => Promise<readonly ScanPage[]>;

interface Kept<T> {
  key: string;
  value: T;
}

async function keptOrFetched<T>(kept: RefObject<Kept<T> | null>, key: string, fetch: () => Promise<T>, worthKeeping: (value: T) => boolean): Promise<T> {
  if (kept.current?.key === key) return kept.current.value;
  const value = await fetch();
  if (worthKeeping(value)) kept.current = { key, value };
  return value;
}

const always = (): boolean => true;
const someRead = (pages: readonly ScanPage[]): boolean => pages.length > 0;

export function useNotePdfFile(download: NotePdfDownload, noteId: string, revision: number): LoadPdf {
  const kept = useRef<Kept<ArrayBuffer> | null>(null);
  return useCallback(
    (signal: AbortSignal) => keptOrFetched(kept, `${noteId}-${revision}`, () => download(noteId, signal), always),
    [download, noteId, revision],
  );
}

export function useNoteScanWords(download: NoteWordsDownload, noteId: string, revision: number): LoadScanWords {
  const kept = useRef<Kept<readonly ScanPage[]> | null>(null);
  return useCallback(
    (signal: AbortSignal) => keptOrFetched(kept, `${noteId}-${revision}`, () => download(noteId, signal), someRead),
    [download, noteId, revision],
  );
}
