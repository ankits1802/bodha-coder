import { renderHook, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import type { PdfFile } from "../pdfFile";
import { usePdfDocument, type PdfDocumentState } from "../usePdfDocument";
import { LETTER, fakePdf, page, run } from "./fakePdf";

const BYTES = new ArrayBuffer(8);
const load = async () => BYTES;
const offline = () => Promise.reject(new Error("offline"));
const LEGAL = { width: 612, height: 1008, transform: [1, 0, 0, -1, 0, 1008] };

function ready(state: PdfDocumentState) {
  if (state.status !== "ready") throw new Error(`the document is ${state.status}`);
  return state;
}

describe("usePdfDocument", () => {
  it("reads every page's size and text once the file opens", async () => {
    const pdf = fakePdf([page(run("Page one", 50, 700)), page(run("Page two", 50, 700))]);
    const { result } = renderHook(() => usePdfDocument(load, { open: pdf.open }));

    expect(result.current.status).toBe("loading");
    await waitFor(() => expect(result.current.status === "ready" && result.current.texts !== null).toBe(true));

    expect(pdf.open).toHaveBeenCalledWith(BYTES);
    const { pages, texts } = ready(result.current);
    expect(pages.map((loaded) => loaded.frame)).toEqual([LETTER, LETTER]);
    expect(texts?.map((text) => [text.frame, text.runs.map((item) => item.text)])).toEqual([
      [LETTER, ["Page one"]],
      [LETTER, ["Page two"]],
    ]);
  });

  it("lays out the pages to be drawn before their text is read", async () => {
    let finish: () => void = () => undefined;
    const textRead = new Promise<void>((resolve) => (finish = resolve));
    const pdf = fakePdf([page(run("Page one", 50, 700))], { textRead });
    const { result } = renderHook(() => usePdfDocument(load, { open: pdf.open }));

    await waitFor(() => expect(result.current.status).toBe("ready"));
    expect(ready(result.current).texts).toBeNull();
    expect(ready(result.current).pages[0]?.source).not.toBeNull();

    finish();
    await waitFor(() => expect(ready(result.current).texts?.[0]?.runs.map((item) => item.text)).toEqual(["Page one"]));
  });

  it("keeps the other pages when one cannot be read, giving it the first page's size and no text", async () => {
    const pdf = fakePdf([{ frame: LEGAL, runs: [run("Page one", 50, 700)] }, page(run("Page two", 50, 700))], { brokenPages: [2] });
    const { result } = renderHook(() => usePdfDocument(load, { open: pdf.open }));

    await waitFor(() => expect(result.current.status === "ready" && result.current.texts !== null).toBe(true));

    const { pages, texts } = ready(result.current);
    expect(pages.map((loaded) => [loaded.source === null, loaded.frame])).toEqual([
      [false, LEGAL],
      [true, LEGAL],
    ]);
    expect(texts?.map((text) => text.runs.length)).toEqual([1, 0]);
  });

  it("reads a page whose text cannot be read as a page without text", async () => {
    const pdf = fakePdf([page(run("Page one", 50, 700)), page(run("Page two", 50, 700))], { brokenTexts: [1] });
    const { result } = renderHook(() => usePdfDocument(load, { open: pdf.open }));

    await waitFor(() => expect(result.current.status === "ready" && result.current.texts !== null).toBe(true));

    const { pages, texts } = ready(result.current);
    expect(pages.every((loaded) => loaded.source !== null)).toBe(true);
    expect(texts?.map((text) => text.runs.map((item) => item.text))).toEqual([[], ["Page two"]]);
  });

  it("fails when no page can be read", async () => {
    const pdf = fakePdf([page(), page()], { brokenPages: [1, 2] });
    const { result } = renderHook(() => usePdfDocument(load, { open: pdf.open }));
    await waitFor(() => expect(result.current.status).toBe("failed"));
  });

  it("destroys the document when the view goes away", async () => {
    const pdf = fakePdf([page(run("Page one", 50, 700))]);
    const { result, unmount } = renderHook(() => usePdfDocument(load, { open: pdf.open }));
    await waitFor(() => expect(result.current.status).toBe("ready"));

    unmount();

    expect(pdf.destroyed()).toBe(true);
  });

  it("stops the download when the view goes away", async () => {
    const pdf = fakePdf([page(run("Page one", 50, 700))]);
    const signals: AbortSignal[] = [];
    const slow = vi.fn((signal: AbortSignal) => {
      signals.push(signal);
      return new Promise<ArrayBuffer>(() => undefined);
    });
    const { unmount } = renderHook(() => usePdfDocument(slow, { open: pdf.open }));
    await waitFor(() => expect(slow).toHaveBeenCalled());
    expect(signals[0]?.aborted).toBe(false);

    unmount();

    expect(signals[0]?.aborted).toBe(true);
    expect(pdf.open).not.toHaveBeenCalled();
  });

  it("destroys a document that opens after the view went away", async () => {
    const pdf = fakePdf([page(run("Page one", 50, 700))]);
    let finish: (file: PdfFile) => void = () => undefined;
    const open = vi.fn(() => new Promise<PdfFile>((resolve) => (finish = resolve)));
    const { unmount } = renderHook(() => usePdfDocument(load, { open }));
    await waitFor(() => expect(open).toHaveBeenCalled());

    unmount();
    finish(pdf.file);

    await waitFor(() => expect(pdf.destroyed()).toBe(true));
  });

  it("fails when the file cannot be fetched or read", async () => {
    const pdf = fakePdf([]);
    const { result } = renderHook(() => usePdfDocument(offline, { open: pdf.open }));
    await waitFor(() => expect(result.current.status).toBe("failed"));
    expect(pdf.open).not.toHaveBeenCalled();

    const broken = vi.fn(() => Promise.reject(new Error("not a PDF")));
    const second = renderHook(() => usePdfDocument(load, { open: broken }));
    await waitFor(() => expect(second.result.current.status).toBe("failed"));
  });
});
