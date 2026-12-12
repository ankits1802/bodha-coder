export interface PageFrame {
  width: number;
  height: number;
  transform: readonly number[];
}

export interface PdfTextRun {
  text: string;
  transform: readonly number[];
  width: number;
  height: number;
  font: string;
  endsLine: boolean;
}

export interface PageText {
  frame: PageFrame;
  runs: readonly PdfTextRun[];
}

export interface ScanWord {
  text: string;
  left: number;
  top: number;
  width: number;
  height: number;
}

export interface ScanPage {
  page: number;
  lines: readonly (readonly ScanWord[])[];
}

export interface ScanReading {
  pages: readonly ScanPage[];
  unread: number;
  unreadPages: readonly number[];
}

export type LoadScanWords = (signal: AbortSignal) => Promise<ScanReading>;

export interface PdfRender {
  done: Promise<void>;
  cancel: () => void;
}

export interface PdfPageSource {
  frame: PageFrame;
  text: () => Promise<PdfTextRun[]>;
  render: (canvas: HTMLCanvasElement, scale: number) => PdfRender;
  release: () => void;
}

export interface PdfFile {
  pageCount: number;
  page: (pageNumber: number) => Promise<PdfPageSource>;
  destroy: () => Promise<void>;
}

export type OpenPdf = (data: ArrayBuffer) => Promise<PdfFile>;
