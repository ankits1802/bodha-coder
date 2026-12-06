"use client";

import { useCallback, useRef } from "react";
import type { LoadPdf } from "@/components/shared/pdf-view/usePdfDocument";

export type NotePdfDownload = (noteId: string, signal: AbortSignal) => Promise<ArrayBuffer>;

interface KeptFile {
  key: string;
  bytes: ArrayBuffer;
}

export function useNotePdfFile(download: NotePdfDownload, noteId: string, revision: number): LoadPdf {
  const kept = useRef<KeptFile | null>(null);
  return useCallback(
    async (signal: AbortSignal) => {
      const key = `${noteId}-${revision}`;
      if (kept.current?.key === key) return kept.current.bytes;
      const bytes = await download(noteId, signal);
      kept.current = { key, bytes };
      return bytes;
    },
    [download, noteId, revision],
  );
}
