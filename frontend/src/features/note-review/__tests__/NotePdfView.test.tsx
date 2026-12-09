import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { page } from "@/components/shared/pdf-view/__tests__/fakePdf";
import { getNoteDocumentFile, getNoteDocumentWords } from "@/lib/api/notes";
import { ADDENDUM, FOCUS_PRESSURE, PDF_PAGE, Review, SCANNED_WORDS, TEXT, withPdf } from "./pdfReview";

vi.mock("@/lib/api/notes", () => ({ getNoteDocumentFile: vi.fn(), getNoteDocumentWords: vi.fn() }));
vi.mock("@/components/shared/pdf-view/pdfjs", () => ({ openPdf: vi.fn() }));

beforeEach(() => window.localStorage.clear());

describe("the note's PDF in note review", () => {
  it("opens on the PDF fitted to the width and draws each highlight as a button over the page", async () => {
    withPdf();
    const onShow = vi.fn();
    const user = userEvent.setup();
    render(<Review onShow={onShow} />);

    expect(await screen.findByRole("img", { name: "Page 1 of 1" })).toBeInTheDocument();
    expect(getNoteDocumentFile).toHaveBeenCalledWith("note-1", expect.any(AbortSignal));
    expect(screen.getByRole("radio", { name: "PDF" })).toBeChecked();
    expect(screen.getByRole("button", { name: "Fit width" })).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByText("Page 1 of 1")).toBeInTheDocument();

    await user.click(await screen.findByRole("button", { name: "blood pressure 150/90" }));
    const card = screen.getByRole("dialog", { name: "Finding" });
    expect(within(card).getByText("Hypertension")).toBeInTheDocument();
    await user.click(within(card).getByRole("button", { name: "Show in findings" }));
    expect(onShow).toHaveBeenCalledWith({ row: "dx:I10", section: "supported" });
  });

  it("opens a highlight from the keyboard", async () => {
    withPdf();
    const user = userEvent.setup();
    render(<Review />);
    const mark = await screen.findByRole("button", { name: "blood pressure 150/90" });

    mark.focus();
    await user.keyboard("{Enter}");

    expect(screen.getByRole("dialog", { name: "Finding" })).toHaveTextContent("Monitored with vitals");
  });

  it("zooms in steps and back to the page width, without announcing every change of width", async () => {
    withPdf();
    const user = userEvent.setup();
    render(<Review />);
    const canvas = await screen.findByRole("img", { name: "Page 1 of 1" });
    expect(screen.getByText("100%")).toBeInTheDocument();
    expect(screen.getByText("100%").closest("output, [aria-live], [role='status']")).toBeNull();

    await user.click(screen.getByRole("button", { name: "Zoom in" }));

    expect(screen.getByText("125%")).toBeInTheDocument();
    expect(canvas.parentElement).toHaveStyle({ width: "1000px" });
    expect(screen.getByRole("button", { name: "Fit width" })).toHaveAttribute("aria-pressed", "false");
    await user.click(screen.getByRole("button", { name: "Fit width" }));
    expect(screen.getByText("100%")).toBeInTheDocument();
  });

  it("marks the quote focused from the findings list on the page", async () => {
    withPdf();
    const user = userEvent.setup();
    render(<Review />);
    const pages = await screen.findByRole("region", { name: "PDF pages" });
    await screen.findByRole("button", { name: "blood pressure 150/90" });

    await user.click(screen.getByRole("button", { name: FOCUS_PRESSURE }));

    expect(pages.querySelector("[data-focused]")).toHaveAttribute("aria-label", "blood pressure 150/90");
    expect(screen.getByRole("radio", { name: "PDF" })).toBeChecked();
  });

  it("says when the PDF is a scan and leaves the highlights to the text", async () => {
    withPdf([page()]);
    const user = userEvent.setup();
    render(<Review />);

    expect(await screen.findByText("This PDF is a scan, so highlights show in Text view")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "blood pressure 150/90" })).not.toBeInTheDocument();
    expect(screen.queryByText(/could not be placed/)).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: FOCUS_PRESSURE }));

    expect(await screen.findByRole("radio", { name: "Text", checked: true })).toBeInTheDocument();
    expect(document.querySelector("[data-focused]")).toHaveTextContent("blood pressure 150/90");
  });

  it("draws the highlights on a scanned page from the words Bodha read from it", async () => {
    withPdf([page()]);
    vi.mocked(getNoteDocumentWords).mockResolvedValue(SCANNED_WORDS);
    render(<Review />);

    expect(await screen.findByRole("button", { name: "blood pressure 150/90" })).toBeInTheDocument();
    expect(getNoteDocumentWords).toHaveBeenCalledWith("note-1", expect.any(AbortSignal));
    expect(screen.queryByText("This PDF is a scan, so highlights show in Text view")).not.toBeInTheDocument();
    expect(screen.getByRole("region", { name: "1 quote could not be placed on the PDF" })).toHaveTextContent("Knee pain on both sides");
  });

  it("asks for no scanned words when every page has its own text", async () => {
    withPdf();
    vi.mocked(getNoteDocumentWords).mockClear();
    render(<Review />);

    await screen.findByRole("button", { name: "blood pressure 150/90" });

    expect(getNoteDocumentWords).not.toHaveBeenCalled();
  });

  it("shows the pages it could read and says which one it could not", async () => {
    withPdf([PDF_PAGE, PDF_PAGE], { brokenPages: [2] });
    render(<Review />);

    expect(await screen.findByRole("img", { name: "Page 1 of 2" })).toBeInTheDocument();
    expect(screen.queryByRole("img", { name: "Page 2 of 2" })).not.toBeInTheDocument();
    expect(screen.getByText("This page could not be shown")).toBeInTheDocument();
    expect(await screen.findByRole("button", { name: "blood pressure 150/90" })).toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("shows the addenda below the PDF with their highlights", async () => {
    withPdf();
    render(<Review texts={[TEXT, ADDENDUM]} />);

    await screen.findByRole("img", { name: "Page 1 of 1" });
    expect(screen.getByRole("heading", { name: /^Addendum · / })).toBeInTheDocument();
    expect(screen.getByText("Stage 3 confirmed.")).toBeInTheDocument();
    expect(screen.queryByText(/Knee pain on both sides\./)).not.toBeInTheDocument();
  });
});
