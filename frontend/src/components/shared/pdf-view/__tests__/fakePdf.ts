import { vi } from "vitest";
import type { OpenPdf, PageFrame, PageText, PdfFile, PdfTextRun } from "../pdfFile";

export const LETTER: PageFrame = { width: 600, height: 800, transform: [1, 0, 0, -1, 0, 800] };

export function run(text: string, x: number, y: number, options: { size?: number; endsLine?: boolean } = {}): PdfTextRun {
  const size = options.size ?? 10;
  return { text, transform: [size, 0, 0, size, x, y], width: text.length * size, height: size, endsLine: options.endsLine ?? false };
}

export function page(...runs: PdfTextRun[]): PageText {
  return { frame: LETTER, runs };
}

export interface FakePdf {
  open: OpenPdf;
  file: PdfFile;
  destroyed: () => boolean;
  rendered: number[];
}

export function fakePdf(pages: PageText[]): FakePdf {
  let destroyed = false;
  const rendered: number[] = [];
  const file: PdfFile = {
    pageCount: pages.length,
    page: async (pageNumber) => {
      const text = pages[pageNumber - 1] ?? page();
      return {
        frame: text.frame,
        text: async () => [...text.runs],
        render: () => {
          rendered.push(pageNumber);
          return { done: Promise.resolve(), cancel: vi.fn() };
        },
      };
    },
    destroy: async () => {
      destroyed = true;
    },
  };
  return { open: vi.fn(async () => file), file, destroyed: () => destroyed, rendered };
}
