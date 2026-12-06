import type { PDFDocumentProxy, PDFPageProxy, RenderTask } from "pdfjs-dist";
import type { TextItem, TextMarkedContent, TextStyle } from "pdfjs-dist/types/src/display/api";
import type { OpenPdf, PdfFile, PdfPageSource, PdfRender, PdfTextRun } from "./pdfFile";

export const PDF_ASSET_ROOT = "/pdfjs";
export const PDF_WORKER_FILE = "pdf.worker.min.mjs";
export const PDF_ASSET_FOLDERS = { decoders: "wasm/", fonts: "standard_fonts/", cmaps: "cmaps/" } as const;

type PdfLibrary = typeof import("pdfjs-dist");

export function pdfAssetUrl(version: string, file = ""): string {
  return `${PDF_ASSET_ROOT}/${version}/${file}`;
}

async function library(): Promise<PdfLibrary> {
  const pdfjs = await import("pdfjs-dist");
  pdfjs.GlobalWorkerOptions.workerSrc = pdfAssetUrl(pdfjs.version, PDF_WORKER_FILE);
  return pdfjs;
}

function isTextItem(item: TextItem | TextMarkedContent): item is TextItem {
  return "str" in item;
}

function runOf(item: TextItem, styles: Record<string, TextStyle>): PdfTextRun {
  const font = styles[item.fontName]?.fontFamily ?? "";
  return { text: item.str, transform: item.transform, width: item.width, height: item.height, font, endsLine: item.hasEOL };
}

async function textOf(page: PDFPageProxy): Promise<PdfTextRun[]> {
  const content = await page.getTextContent();
  return content.items.filter(isTextItem).map((item) => runOf(item, content.styles));
}

function pageOf(pdfjs: PdfLibrary, page: PDFPageProxy): PdfPageSource {
  const viewport = page.getViewport({ scale: 1 });
  let drawing: RenderTask | null = null;
  const cancelled = (error: unknown) => {
    if (!(error instanceof pdfjs.RenderingCancelledException)) throw error;
  };
  const render = (canvas: HTMLCanvasElement, scale: number): PdfRender => {
    const task = page.render({ canvas, viewport: page.getViewport({ scale }) });
    drawing = task;
    const settle = () => {
      if (drawing === task) drawing = null;
    };
    const done = task.promise.then(settle, (error: unknown) => {
      settle();
      cancelled(error);
    });
    return { done, cancel: () => task.cancel() };
  };
  const release = () => {
    drawing?.cancel();
    drawing = null;
    page.cleanup();
  };
  return { frame: { width: viewport.width, height: viewport.height, transform: viewport.transform }, text: () => textOf(page), render, release };
}

function fileOf(pdfjs: PdfLibrary, document: PDFDocumentProxy, destroy: () => Promise<void>): PdfFile {
  return { pageCount: document.numPages, page: async (pageNumber) => pageOf(pdfjs, await document.getPage(pageNumber)), destroy };
}

export const openPdf: OpenPdf = async (data) => {
  const pdfjs = await library();
  const task = pdfjs.getDocument({
    data: new Uint8Array(data.slice(0)),
    useWasm: false,
    wasmUrl: pdfAssetUrl(pdfjs.version, PDF_ASSET_FOLDERS.decoders),
    standardFontDataUrl: pdfAssetUrl(pdfjs.version, PDF_ASSET_FOLDERS.fonts),
    cMapUrl: pdfAssetUrl(pdfjs.version, PDF_ASSET_FOLDERS.cmaps),
    cMapPacked: true,
    enableXfa: false,
    disableWorkerRendering: true,
    verbosity: pdfjs.VerbosityLevel.ERRORS,
  });
  try {
    return fileOf(pdfjs, await task.promise, () => task.destroy());
  } catch (error) {
    await task.destroy();
    throw error;
  }
};
