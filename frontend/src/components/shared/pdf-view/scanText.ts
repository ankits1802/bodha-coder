import { runOverBox } from "./pdfBoxes";
import type { PageFrame, PageText, PdfTextRun, ScanPage, ScanWord } from "./pdfFile";
import { MIN_TEXT_LAYER_CHARS, pdfText } from "./pdfMarks";

const PAGE_SPACE: readonly number[] = [1, 0, 0, 1, 0, 0];
const WORD_GAP: PdfTextRun = { text: " ", transform: PAGE_SPACE, width: 0, height: 0, font: "", endsLine: false };

function wordRun(word: ScanWord, frame: PageFrame, endsLine: boolean): PdfTextRun {
  const box = { x: word.left * frame.width, y: word.top * frame.height, width: word.width * frame.width, height: word.height * frame.height };
  return runOverBox(word.text, box, endsLine);
}

function lineRuns(line: readonly ScanWord[], frame: PageFrame): PdfTextRun[] {
  return line.flatMap((word, index) => {
    const last = index === line.length - 1;
    const run = wordRun(word, frame, last);
    return last ? [run] : [run, WORD_GAP];
  });
}

export function scanPageText(frame: PageFrame, page: ScanPage): PageText {
  const runs = page.lines.flatMap((line) => lineRuns(line, frame));
  return { frame: { width: frame.width, height: frame.height, transform: PAGE_SPACE }, runs };
}

export function lacksOwnText(text: PageText): boolean {
  return pdfText([text]).trim().length < MIN_TEXT_LAYER_CHARS;
}

export function needsScanWords(texts: readonly PageText[]): boolean {
  return texts.some(lacksOwnText);
}

export function withScanWords(texts: readonly PageText[], pages: readonly ScanPage[]): PageText[] {
  const read = new Map(pages.map((page) => [page.page, page]));
  return texts.map((text, index) => {
    const page = read.get(index + 1);
    return page && page.lines.length > 0 && lacksOwnText(text) ? scanPageText(text.frame, page) : text;
  });
}
