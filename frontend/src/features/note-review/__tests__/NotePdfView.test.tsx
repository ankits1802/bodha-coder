import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { page } from "@/components/shared/pdf-view/__tests__/fakePdf";
import { getNoteDocumentFile } from "@/lib/api/notes";
import { ADDENDUM, FOCUS_PRESSURE, Review, TEXT, withPdf } from "./pdfReview";

vi.mock("@/lib/api/notes", () => ({ getNoteDocumentFile: vi.fn() }));
vi.mock("@/components/shared/pdf-view/pdfjs", () => ({ openPdf: vi.fn() }));

beforeEach(() => window.localStorage.clear());

describe("the note's PDF in note review", () => {
  it("opens on the PDF fitted to the width and draws each highlight as a button over the page", async () => {
    withPdf();
    const onShow = vi.fn();
    const user = userEvent.setup();
    render(<Review onShow={onShow} />);

    expect(await screen.findByRole("img", { name: "Page 1 of 1" })).toBeInTheDocument();
    expect(getNoteDocumentFile).toHaveBeenCalledWith("note-1");
    expect(screen.getByRole("radio", { name: "PDF" })).toBeChecked();
    expect(screen.getByRole("button", { name: "Fit width" })).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByText("Page 1 of 1")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "blood pressure 150/90" }));
    const card = screen.getByRole("dialog", { name: "Finding" });
    expect(within(card).getByText("Hypertension")).toBeInTheDocument();
    await user.click(within(card).getByRole("button", { name: "Show in findings" }));
    expect(onShow).toHaveBeenCalledWith({ row: "dx:I10", supported: true });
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

  it("zooms in steps and back to the page width", async () => {
    withPdf();
    const user = userEvent.setup();
    render(<Review />);
    const canvas = await screen.findByRole("img", { name: "Page 1 of 1" });
    expect(screen.getByText("100%")).toBeInTheDocument();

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

    await user.click(screen.getByRole("button", { name: FOCUS_PRESSURE }));

    expect(pages.querySelector("[data-focused]")).toHaveAttribute("aria-label", "blood pressure 150/90");
  });

  it("says when the PDF is a scan and leaves the highlights to the text", async () => {
    withPdf([page()]);
    render(<Review />);

    expect(await screen.findByText("This PDF is a scan, so highlights show in Text view")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "blood pressure 150/90" })).not.toBeInTheDocument();
    expect(screen.queryByText(/could not be placed/)).not.toBeInTheDocument();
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
