import type { PDFDocumentProxy, PDFPageProxy } from "pdfjs-dist";
import type { TextItem, TextMarkedContent } from "pdfjs-dist/types/src/display/api";
import type { OpenPdf, PdfFile, PdfPageSource, PdfTextRun } from "./pdfFile";

export const PDF_ASSET_ROOT = "/pdfjs";
const WORKER_FILE = "pdf.worker.min.mjs";

type PdfLibrary = typeof import("pdfjs-dist");

export function pdfAssetUrl(version: string, file = ""): string {
  return `${PDF_ASSET_ROOT}/${version}/${file}`;
}

async function library(): Promise<PdfLibrary> {
  const pdfjs = await import("pdfjs-dist");
  pdfjs.GlobalWorkerOptions.workerSrc = pdfAssetUrl(pdfjs.version, WORKER_FILE);
  return pdfjs;
}

function isTextItem(item: TextItem | TextMarkedContent): item is TextItem {
  return "str" in item;
}

function runOf(item: TextItem): PdfTextRun {
  return { text: item.str, transform: item.transform, width: item.width, height: item.height, endsLine: item.hasEOL };
}

function pageOf(pdfjs: PdfLibrary, page: PDFPageProxy): PdfPageSource {
  const viewport = page.getViewport({ scale: 1 });
  const cancelled = (error: unknown) => {
    if (!(error instanceof pdfjs.RenderingCancelledException)) throw error;
  };
  return {
    frame: { width: viewport.width, height: viewport.height, transform: viewport.transform },
    text: async () => (await page.getTextContent()).items.filter(isTextItem).map(runOf),
    render: (canvas, scale) => {
      const task = page.render({ canvas, viewport: page.getViewport({ scale }) });
      return { done: task.promise.catch(cancelled), cancel: () => task.cancel() };
    },
  };
}

function fileOf(pdfjs: PdfLibrary, document: PDFDocumentProxy, destroy: () => Promise<void>): PdfFile {
  return { pageCount: document.numPages, page: async (pageNumber) => pageOf(pdfjs, await document.getPage(pageNumber)), destroy };
}

export const openPdf: OpenPdf = async (data) => {
  const pdfjs = await library();
  const task = pdfjs.getDocument({
    data: new Uint8Array(data),
    useWasm: false,
    wasmUrl: pdfAssetUrl(pdfjs.version, "wasm/"),
    standardFontDataUrl: pdfAssetUrl(pdfjs.version, "standard_fonts/"),
    cMapUrl: pdfAssetUrl(pdfjs.version, "cmaps/"),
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
