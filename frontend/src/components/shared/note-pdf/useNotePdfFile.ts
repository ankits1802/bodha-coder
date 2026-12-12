"use client";

import { useCallback, useRef, type RefObject } from "react";
import type { LoadScanWords, ScanReading } from "@/components/shared/pdf-view/pdfFile";
import type { LoadPdf } from "@/components/shared/pdf-view/usePdfDocument";
import type { DocumentWords } from "@/lib/api/types";

export type NotePdfDownload = (noteId: string, signal: AbortSignal) => Promise<ArrayBuffer>;
export type NoteWordsDownload = (noteId: string, signal: AbortSignal) => Promise<DocumentWords>;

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
const someRead = (reading: ScanReading): boolean => reading.pages.length > 0;

export function scanReading(words: DocumentWords): ScanReading {
  return { pages: words.pages, unread: words.unread, unreadPages: words.unread_pages };
}

export function useNotePdfFile(download: NotePdfDownload, noteId: string, revision: number): LoadPdf {
  const kept = useRef<Kept<ArrayBuffer> | null>(null);
  return useCallback(
    (signal: AbortSignal) => keptOrFetched(kept, `${noteId}-${revision}`, () => download(noteId, signal), always),
    [download, noteId, revision],
  );
}

export function useNoteScanWords(download: NoteWordsDownload, noteId: string, revision: number): LoadScanWords {
  const kept = useRef<Kept<ScanReading> | null>(null);
  return useCallback(
    (signal: AbortSignal) => keptOrFetched(kept, `${noteId}-${revision}`, async () => scanReading(await download(noteId, signal)), someRead),
    [download, noteId, revision],
  );
}
