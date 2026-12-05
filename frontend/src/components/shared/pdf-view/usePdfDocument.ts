"use client";

import { useEffect, useState } from "react";
import type { OpenPdf, PageText, PdfFile, PdfPageSource } from "./pdfFile";
import { openPdf } from "./pdfjs";

export interface LoadedPage {
  source: PdfPageSource;
  text: PageText;
}

export type PdfDocumentState = { status: "loading" } | { status: "failed" } | { status: "ready"; pages: LoadedPage[] };

async function loadedPages(file: PdfFile): Promise<LoadedPage[]> {
  const numbers = Array.from({ length: file.pageCount }, (_, index) => index + 1);
  return Promise.all(
    numbers.map(async (pageNumber) => {
      const source = await file.page(pageNumber);
      return { source, text: { frame: source.frame, runs: await source.text() } };
    }),
  );
}

export function usePdfDocument(load: () => Promise<ArrayBuffer>, open: OpenPdf = openPdf): PdfDocumentState {
  const [state, setState] = useState<PdfDocumentState>({ status: "loading" });

  useEffect(() => {
    let live = true;
    let opened: PdfFile | null = null;
    async function read(): Promise<void> {
      const file = await open(await load());
      opened = file;
      if (!live) {
        await file.destroy();
        return;
      }
      const pages = await loadedPages(file);
      if (live) setState({ status: "ready", pages });
    }
    read().catch(() => {
      if (live) setState({ status: "failed" });
    });
    return () => {
      live = false;
      void opened?.destroy();
    };
  }, [load, open]);

  return state;
}
