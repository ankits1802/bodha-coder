import { vi } from "vitest";
import type { OpenPdf, PageFrame, PageText, PdfFile, PdfPageSource, PdfTextRun } from "../pdfFile";

export const LETTER: PageFrame = { width: 600, height: 800, transform: [1, 0, 0, -1, 0, 800] };

interface RunOptions {
  size?: number;
  endsLine?: boolean;
  font?: string;
}

export function run(text: string, x: number, y: number, options: RunOptions = {}): PdfTextRun {
  const size = options.size ?? 10;
  const font = options.font ?? "sans-serif";
  return { text, transform: [size, 0, 0, size, x, y], width: text.length * size, height: size, font, endsLine: options.endsLine ?? false };
}

export function page(...runs: PdfTextRun[]): PageText {
  return { frame: LETTER, runs };
}

export const SPLIT_QUOTE = "continue lisinopril 20 mg daily and recheck blood pressure in two weeks";
export const SPLIT_NOTE = `Plan: ${SPLIT_QUOTE}. Vitals: BP 150/90 sitting. Pulse 88, weight 82 kg.`;
export const TWO_COLUMNS = page(
  run("Plan: continue lisinopril 20 mg daily", 50, 700),
  run(" ", 300, 700),
  run("Vitals: BP 150/90 sitting", 330, 700, { endsLine: true }),
  run("and recheck blood pressure in two weeks.", 50, 686),
  run(" ", 300, 686),
  run("Pulse 88, weight 82 kg", 330, 686, { endsLine: true }),
);

export interface FakePdfOptions {
  brokenPages?: number[];
  brokenTexts?: number[];
  textRead?: Promise<void>;
}

export interface FakePdf {
  open: OpenPdf;
  file: PdfFile;
  destroyed: () => boolean;
  rendered: number[];
  released: number[];
}

type Drawing = Pick<FakePdf, "rendered" | "released">;

function sourceOf(text: PageText, pageNumber: number, drawing: Drawing, options: FakePdfOptions): PdfPageSource {
  return {
    frame: text.frame,
    text: async () => {
      await options.textRead;
      if (options.brokenTexts?.includes(pageNumber)) throw new Error(`the text of page ${pageNumber} is unreadable`);
      return [...text.runs];
    },
    render: () => {
      drawing.rendered.push(pageNumber);
      return { done: Promise.resolve(), cancel: vi.fn() };
    },
    release: () => {
      drawing.released.push(pageNumber);
    },
  };
}

export function fakePdf(pages: PageText[], options: FakePdfOptions = {}): FakePdf {
  let destroyed = false;
  const drawing: Drawing = { rendered: [], released: [] };
  const file: PdfFile = {
    pageCount: pages.length,
    page: async (pageNumber) => {
      if (options.brokenPages?.includes(pageNumber)) throw new Error(`page ${pageNumber} is unreadable`);
      return sourceOf(pages[pageNumber - 1] ?? page(), pageNumber, drawing, options);
    },
    destroy: async () => {
      destroyed = true;
    },
  };
  return { open: vi.fn(async () => file), file, destroyed: () => destroyed, ...drawing };
}
