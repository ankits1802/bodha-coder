import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { getNoteDocumentFile } from "@/lib/api/notes";
import { NOTE_VIEW_KEY } from "@/components/shared/note-pdf/useNoteView";
import { Review, withPdf } from "./pdfReview";

vi.mock("@/lib/api/notes", () => ({ getNoteDocumentFile: vi.fn(), getNoteDocumentWords: vi.fn() }));
vi.mock("@/components/shared/pdf-view/pdfjs", () => ({ openPdf: vi.fn() }));

beforeEach(() => window.localStorage.clear());

describe("NotePanel's Text and PDF views", () => {
  it("lists the quotes the PDF does not hold and opens the text at one", async () => {
    withPdf();
    const user = userEvent.setup();
    render(<Review />);

    const missing = await screen.findByRole("region", { name: "1 quote could not be placed on the PDF" });
    await user.click(within(missing).getByRole("button", { name: "Knee pain on both sides" }));

    expect(screen.getByRole("radio", { name: "Text" })).toBeChecked();
    expect(document.querySelector("[data-focused]")).toHaveTextContent("Knee pain on both sides");
    await waitFor(() => expect(screen.getByRole("button", { name: "Knee pain on both sides" })).toHaveFocus());
    expect(window.localStorage.getItem(NOTE_VIEW_KEY)).toBeNull();
  });

  it("falls back to the text with an alert when the PDF cannot be shown", async () => {
    withPdf();
    vi.mocked(getNoteDocumentFile).mockRejectedValue(new Error("offline"));
    render(<Review />);

    expect(await screen.findByRole("alert")).toHaveTextContent("The PDF could not be shown.");
    expect(screen.getByRole("radio", { name: "Text" })).toBeChecked();
    expect(screen.getByRole("button", { name: "blood pressure 150/90" })).toBeInTheDocument();
    expect(window.localStorage.getItem(NOTE_VIEW_KEY)).toBeNull();
  });

  it("tries the PDF again when it is chosen after a failure", async () => {
    withPdf();
    vi.mocked(getNoteDocumentFile).mockRejectedValueOnce(new Error("offline"));
    const user = userEvent.setup();
    render(<Review />);
    await screen.findByRole("alert");

    await user.click(screen.getByRole("radio", { name: "PDF" }));

    expect(await screen.findByRole("img", { name: "Page 1 of 1" })).toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("keeps the downloaded PDF while the review is open, so switching views fetches it once", async () => {
    withPdf();
    const user = userEvent.setup();
    render(<Review />);
    await screen.findByRole("img", { name: "Page 1 of 1" });

    await user.click(screen.getByRole("radio", { name: "Text" }));
    await user.click(screen.getByRole("radio", { name: "PDF" }));

    expect(await screen.findByRole("img", { name: "Page 1 of 1" })).toBeInTheDocument();
    expect(getNoteDocumentFile).toHaveBeenCalledTimes(1);
  });

  it("remembers the chosen view on this device", async () => {
    withPdf();
    const user = userEvent.setup();
    const first = render(<Review />);
    await screen.findByRole("img", { name: "Page 1 of 1" });

    await user.click(screen.getByRole("radio", { name: "Text" }));
    expect(window.localStorage.getItem(NOTE_VIEW_KEY)).toBe("text");
    first.unmount();
    vi.mocked(getNoteDocumentFile).mockClear();
    render(<Review />);

    expect(screen.getByRole("radio", { name: "Text" })).toBeChecked();
    expect(getNoteDocumentFile).not.toHaveBeenCalled();
  });
});
