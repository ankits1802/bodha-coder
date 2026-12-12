import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { fakePdf, page } from "@/components/shared/pdf-view/__tests__/fakePdf";
import type { ScanReading } from "@/components/shared/pdf-view/pdfFile";
import { openPdf } from "@/components/shared/pdf-view/pdfjs";
import { NotePdfView } from "../NotePdfView";
import { pageRanges } from "../pageRanges";
import { NOTE_PDF_TEXT } from "../strings";

vi.mock("@/components/shared/pdf-view/pdfjs", () => ({ openPdf: vi.fn() }));

const SIGNED = { page: 1, lines: [[{ text: "Signed", left: 0.1, top: 0.9, width: 0.1, height: 0.02 }]] };

function renderScan(reading: ScanReading) {
  vi.mocked(openPdf).mockImplementation(fakePdf([page(), page(), page(), page()]).open);
  render(
    <NotePdfView
      load={async () => new ArrayBuffer(8)}
      loadWords={async () => reading}
      marks={[]}
      sources={[]}
      focusTurn={0}
      openPending={false}
      onQuote={vi.fn()}
      onFocusMissed={vi.fn()}
      onOpenPdf={vi.fn()}
      onFailed={vi.fn()}
    />,
  );
}

describe("scanned pages past the reading cap", () => {
  it.each([
    [[21, 22, 23, 48], "21–23, 48"],
    [[5, 3, 4, 4], "3–5"],
    [[7], "7"],
  ])("writes %j as %s", (pages, written) => {
    expect(pageRanges(pages)).toBe(written);
  });

  it.each([
    [{ count: 28, pages: Array.from({ length: 28 }, (_, index) => index + 21) }, "Scanned pages 21–48 not read for highlights"],
    [{ count: 1, pages: [9] }, "Scanned page 9 not read for highlights"],
    [{ count: 28, pages: [] }, "28 scanned pages not read for highlights"],
    [{ count: 1, pages: [] }, "1 scanned page not read for highlights"],
  ])("says which pages were not read", (unread, line) => {
    expect(NOTE_PDF_TEXT.pdf.unread(unread)).toBe(line);
  });

  it("names the pages under the PDF toolbar", async () => {
    renderScan({ pages: [SIGNED], unread: 3, unreadPages: [2, 3, 4] });

    expect(await screen.findByText("Scanned pages 2–4 not read for highlights")).toBeInTheDocument();
  });

  it("says nothing when every scanned page was read", async () => {
    renderScan({ pages: [SIGNED], unread: 0, unreadPages: [] });

    expect(await screen.findByText(NOTE_PDF_TEXT.pdf.scan)).toBeInTheDocument();
    expect(screen.queryByText(/not read for highlights/)).not.toBeInTheDocument();
  });
});
