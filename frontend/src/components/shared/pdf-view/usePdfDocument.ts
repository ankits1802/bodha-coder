"use client";

import { useEffect, useState } from "react";
import type { LoadScanWords, OpenPdf, PageFrame, PageText, PdfFile, PdfPageSource, PdfTextRun } from "./pdfFile";
import { openPdf } from "./pdfjs";
import { needsScanWords, withScanWords } from "./scanText";

export interface LoadedPage {
  source: PdfPageSource | null;
  frame: PageFrame;
}

export type LoadPdf = (signal: AbortSignal) => Promise<ArrayBuffer>;

export interface UnreadScan {
  count: number;
  pages: readonly number[];
}

export type PdfDocumentState =
  | { status: "loading" }
  | { status: "failed" }
  | { status: "ready"; pages: LoadedPage[]; texts: PageText[] | null; unread: UnreadScan | null };

interface PlaceableTexts {
  texts: PageText[];
  unread: UnreadScan | null;
}

export interface PdfDocumentOptions {
  open?: OpenPdf;
  words?: LoadScanWords;
}

async function loadedPages(file: PdfFile): Promise<LoadedPage[]> {
  const numbers = Array.from({ length: file.pageCount }, (_, index) => index + 1);
  const settled = await Promise.allSettled(numbers.map((pageNumber) => file.page(pageNumber)));
  const sources = settled.map((result) => (result.status === "fulfilled" ? result.value : null));
  const known = sources.find((source) => source !== null);
  if (!known) throw new Error(`none of the ${file.pageCount} pages of the PDF could be read`);
  return sources.map((source) => ({ source, frame: source?.frame ?? known.frame }));
}

async function pageTexts(pages: readonly LoadedPage[]): Promise<PageText[]> {
  const empty: PdfTextRun[] = [];
  const settled = await Promise.allSettled(pages.map((page) => (page.source ? page.source.text() : Promise.resolve(empty))));
  return pages.map((page, index) => {
    const result = settled[index];
    return { frame: page.frame, runs: result?.status === "fulfilled" ? result.value : empty };
  });
}

async function placeableTexts(texts: PageText[], words: LoadScanWords | undefined, signal: AbortSignal): Promise<PlaceableTexts> {
  if (!words || !needsScanWords(texts)) return { texts, unread: null };
  try {
    const reading = await words(signal);
    const unread = reading.unread > 0 ? { count: reading.unread, pages: reading.unreadPages } : null;
    return { texts: withScanWords(texts, reading.pages), unread };
  } catch {
    return { texts, unread: null };
  }
}

export function usePdfDocument(load: LoadPdf, { open = openPdf, words }: PdfDocumentOptions = {}): PdfDocumentState {
  const [state, setState] = useState<PdfDocumentState>({ status: "loading" });

  useEffect(() => {
    const download = new AbortController();
    const live = () => !download.signal.aborted;
    let opened: PdfFile | null = null;
    async function read(): Promise<void> {
      const file = await open(await load(download.signal));
      opened = file;
      if (!live()) {
        await file.destroy();
        return;
      }
      const pages = await loadedPages(file);
      if (!live()) return;
      setState({ status: "ready", pages, texts: null, unread: null });
      const placeable = await placeableTexts(await pageTexts(pages), words, download.signal);
      if (live()) setState({ status: "ready", pages, ...placeable });
    }
    read().catch(() => {
      if (live()) setState({ status: "failed" });
    });
    return () => {
      download.abort();
      void opened?.destroy();
    };
  }, [load, open, words]);

  return state;
}
