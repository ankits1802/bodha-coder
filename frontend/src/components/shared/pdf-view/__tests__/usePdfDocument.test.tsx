import { renderHook, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import type { PdfFile } from "../pdfFile";
import { usePdfDocument } from "../usePdfDocument";
import { LETTER, fakePdf, page, run } from "./fakePdf";

const BYTES = new ArrayBuffer(8);
const load = async () => BYTES;
const offline = () => Promise.reject(new Error("offline"));

describe("usePdfDocument", () => {
  it("reads every page's size and text once the file opens", async () => {
    const pdf = fakePdf([page(run("Page one", 50, 700)), page(run("Page two", 50, 700))]);
    const { result } = renderHook(() => usePdfDocument(load, pdf.open));

    expect(result.current.status).toBe("loading");
    await waitFor(() => expect(result.current.status).toBe("ready"));

    expect(pdf.open).toHaveBeenCalledWith(BYTES);
    const pages = result.current.status === "ready" ? result.current.pages : [];
    expect(pages.map((loaded) => [loaded.text.frame, loaded.text.runs.map((item) => item.text)])).toEqual([
      [LETTER, ["Page one"]],
      [LETTER, ["Page two"]],
    ]);
  });

  it("destroys the document when the view goes away", async () => {
    const pdf = fakePdf([page(run("Page one", 50, 700))]);
    const { result, unmount } = renderHook(() => usePdfDocument(load, pdf.open));
    await waitFor(() => expect(result.current.status).toBe("ready"));

    unmount();

    expect(pdf.destroyed()).toBe(true);
  });

  it("destroys a document that opens after the view went away", async () => {
    const pdf = fakePdf([page(run("Page one", 50, 700))]);
    let finish: (file: PdfFile) => void = () => undefined;
    const open = vi.fn(() => new Promise<PdfFile>((resolve) => (finish = resolve)));
    const { unmount } = renderHook(() => usePdfDocument(load, open));
    await waitFor(() => expect(open).toHaveBeenCalled());

    unmount();
    finish(pdf.file);

    await waitFor(() => expect(pdf.destroyed()).toBe(true));
  });

  it("fails when the file cannot be fetched or read", async () => {
    const pdf = fakePdf([]);
    const { result } = renderHook(() => usePdfDocument(offline, pdf.open));
    await waitFor(() => expect(result.current.status).toBe("failed"));
    expect(pdf.open).not.toHaveBeenCalled();

    const broken = vi.fn(() => Promise.reject(new Error("not a PDF")));
    const second = renderHook(() => usePdfDocument(load, broken));
    await waitFor(() => expect(second.result.current.status).toBe("failed"));
  });
});
