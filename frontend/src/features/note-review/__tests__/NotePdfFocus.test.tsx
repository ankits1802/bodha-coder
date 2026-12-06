import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { NOTE_VIEW_KEY } from "@/components/shared/note-pdf/useNoteView";
import { ADDENDUM, KNEE_QUOTE, PRESSURE_QUOTE, Review, TEXT, WRAPPED_PAGE, focusLabel, withPdf } from "./pdfReview";

vi.mock("@/lib/api/notes", () => ({ getNoteDocumentFile: vi.fn(), getNoteDocumentWords: vi.fn() }));
vi.mock("@/components/shared/pdf-view/pdfjs", () => ({ openPdf: vi.fn() }));

beforeEach(() => window.localStorage.clear());

const UNPLACED = "1 quote could not be placed on the PDF";

describe("showing a quote in the note while the PDF is open", () => {
  it("opens the Text view at a quote the PDF cannot place, for this visit only", async () => {
    withPdf();
    const user = userEvent.setup();
    render(<Review focusable={[KNEE_QUOTE]} />);
    await screen.findByRole("region", { name: UNPLACED });

    await user.click(screen.getByRole("button", { name: focusLabel(KNEE_QUOTE) }));

    expect(await screen.findByRole("radio", { name: "Text", checked: true })).toBeInTheDocument();
    await waitFor(() => expect(screen.getByRole("button", { name: KNEE_QUOTE })).toHaveFocus());
    expect(window.localStorage.getItem(NOTE_VIEW_KEY)).toBeNull();

    await user.click(screen.getByRole("radio", { name: "PDF" }));
    await screen.findByRole("region", { name: UNPLACED });
    expect(screen.getByRole("radio", { name: "PDF" })).toBeChecked();
  });

  it("stays on the PDF for a quote an addendum below it holds", async () => {
    withPdf();
    const user = userEvent.setup();
    render(<Review texts={[TEXT, ADDENDUM]} focusable={["Stage 3 confirmed"]} />);
    await screen.findByRole("region", { name: UNPLACED });

    await user.click(screen.getByRole("button", { name: focusLabel("Stage 3 confirmed") }));

    expect(screen.getByRole("radio", { name: "PDF" })).toBeChecked();
    expect(document.querySelector("[data-focused]")).toHaveTextContent("Stage 3 confirmed");
  });
});

describe("a highlight that wraps onto a second line of the PDF", () => {
  it("opens the card beside the line that was clicked and gives focus back to the highlight's first line", async () => {
    withPdf([WRAPPED_PAGE]);
    const user = userEvent.setup();
    render(<Review />);
    const start = await screen.findByRole("button", { name: PRESSURE_QUOTE });
    const pages = screen.getByRole("region", { name: "PDF pages" });
    const lines = pages.querySelectorAll<HTMLElement>("span[aria-hidden='true']");
    expect(lines).toHaveLength(1);
    const second = lines[0] as HTMLElement;
    vi.spyOn(second, "getBoundingClientRect").mockReturnValue({ top: 300, bottom: 314, left: 120, right: 180, width: 60, height: 14, x: 120, y: 300, toJSON: () => ({}) });

    await user.click(second);

    const card = screen.getByRole("dialog", { name: "Finding" });
    expect(card).toHaveStyle({ top: "318px", left: "120px" });
    await user.keyboard("{Escape}");
    expect(screen.queryByRole("dialog", { name: "Finding" })).not.toBeInTheDocument();
    expect(start).toHaveFocus();
  });
});
