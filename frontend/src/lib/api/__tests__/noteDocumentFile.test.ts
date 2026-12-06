import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { getNoteDocumentFile, getNoteDocumentWords } from "@/lib/api/notes";

const PDF_START = [0x25, 0x50, 0x44, 0x46];

describe("getNoteDocumentFile", () => {
  const fetchMock = vi.fn<typeof fetch>();

  beforeEach(() => {
    vi.stubGlobal("fetch", fetchMock);
    fetchMock.mockReset();
  });

  afterEach(() => vi.unstubAllGlobals());

  it("reads the note's PDF through the API, never from a signed link", async () => {
    fetchMock.mockResolvedValueOnce(new Response(new Uint8Array(PDF_START), { status: 200, headers: { "Content-Type": "application/pdf" } }));

    const bytes = await getNoteDocumentFile("note/1");

    expect(fetchMock.mock.calls[0]?.[0]).toBe("/api/notes/note%2F1/document/file");
    expect([...new Uint8Array(bytes)]).toEqual(PDF_START);
  });

  it("hands the caller's abort signal to the download, so leaving the view stops it", async () => {
    fetchMock.mockResolvedValueOnce(new Response(new Uint8Array(PDF_START), { status: 200, headers: { "Content-Type": "application/pdf" } }));
    const download = new AbortController();

    await getNoteDocumentFile("note-1", download.signal);

    expect(fetchMock.mock.calls[0]?.[1]?.signal).toBe(download.signal);
  });
});

describe("getNoteDocumentWords", () => {
  const fetchMock = vi.fn<typeof fetch>();

  beforeEach(() => {
    vi.stubGlobal("fetch", fetchMock);
    fetchMock.mockReset();
  });

  afterEach(() => vi.unstubAllGlobals());

  it("reads the words of the note's scanned pages through the API with the caller's abort signal", async () => {
    const words = { state: "waiting", pages: [] };
    fetchMock.mockResolvedValueOnce(new Response(JSON.stringify(words), { status: 200, headers: { "Content-Type": "application/json" } }));
    const view = new AbortController();

    expect(await getNoteDocumentWords("note/1", view.signal)).toEqual(words);
    expect(fetchMock.mock.calls[0]?.[0]).toBe("/api/notes/note%2F1/document/words");
    expect(fetchMock.mock.calls[0]?.[1]?.signal).toBe(view.signal);
  });
});
