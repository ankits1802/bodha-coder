import { renderHook, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import type { ScanPage, ScanReading } from "../pdfFile";
import { usePdfDocument, type PdfDocumentState } from "../usePdfDocument";
import { fakePdf, page, run } from "./fakePdf";

const load = async () => new ArrayBuffer(8);
const OWN_TEXT = "Assessment and plan: type 2 diabetes with hyperglycemia, increase metformin; hypertension above goal, add amlodipine.";
const SIGNED: ScanPage[] = [{ page: 1, lines: [[{ text: "Signed", left: 0.1, top: 0.9, width: 0.1, height: 0.02 }]] }];
const SCANNED: ScanReading = { pages: SIGNED, unread: 0, unreadPages: [] };

function readTexts(state: PdfDocumentState) {
  if (state.status !== "ready" || state.texts === null) throw new Error(`the document is ${state.status}`);
  return state.texts.map((text) => text.runs.map((item) => item.text));
}

describe("usePdfDocument with the words read from scanned pages", () => {
  it("reads a page without text from the words Bodha read from its scan", async () => {
    const pdf = fakePdf([page(), page(run(OWN_TEXT, 50, 700))]);
    const words = vi.fn(async () => SCANNED);
    const { result } = renderHook(() => usePdfDocument(load, { open: pdf.open, words }));

    await waitFor(() => expect(result.current.status === "ready" && result.current.texts !== null).toBe(true));

    expect(words).toHaveBeenCalledWith(expect.any(AbortSignal));
    expect(readTexts(result.current)).toEqual([["Signed"], [OWN_TEXT]]);
  });

  it("asks for no scanned words when every page has its own text", async () => {
    const pdf = fakePdf([page(run(OWN_TEXT, 50, 700))]);
    const words = vi.fn(async () => SCANNED);
    const { result } = renderHook(() => usePdfDocument(load, { open: pdf.open, words }));

    await waitFor(() => expect(result.current.status === "ready" && result.current.texts !== null).toBe(true));

    expect(words).not.toHaveBeenCalled();
  });

  it("passes on the scanned pages Bodha did not read, and none when every scanned page was read", async () => {
    const pdf = fakePdf([page(), page(), page()]);
    const capped = vi.fn(async () => ({ pages: SIGNED, unread: 2, unreadPages: [2, 3] }));
    const { result } = renderHook(() => usePdfDocument(load, { open: pdf.open, words: capped }));

    await waitFor(() => expect(result.current.status === "ready" && result.current.texts !== null).toBe(true));

    expect(result.current.status === "ready" && result.current.unread).toEqual({ count: 2, pages: [2, 3] });
    const read = renderHook(() => usePdfDocument(load, { open: fakePdf([page()]).open, words: vi.fn(async () => SCANNED) }));
    await waitFor(() => expect(read.result.current.status === "ready" && read.result.current.texts !== null).toBe(true));
    expect(read.result.current.status === "ready" && read.result.current.unread).toBeNull();
  });

  it("keeps a page without text as it is when its words cannot be fetched", async () => {
    const pdf = fakePdf([page()]);
    const words = vi.fn(() => Promise.reject(new Error("offline")));
    const { result } = renderHook(() => usePdfDocument(load, { open: pdf.open, words }));

    await waitFor(() => expect(result.current.status === "ready" && result.current.texts !== null).toBe(true));

    expect(readTexts(result.current)).toEqual([[]]);
  });
});
