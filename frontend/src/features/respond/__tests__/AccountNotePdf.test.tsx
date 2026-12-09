import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { AnchorHTMLAttributes, ReactNode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { fakePdf, page, run } from "@/components/shared/pdf-view/__tests__/fakePdf";
import { openPdf } from "@/components/shared/pdf-view/pdfjs";
import { CODER } from "@/features/queue/__tests__/fixtures";
import { getMyNote, getMyNoteDocumentFile } from "@/lib/api/myNotes";
import type { LevelChangeView, User } from "@/lib/api/types";
import { clearSession, setSession } from "@/lib/session/store";
import { AccountNoteScreen } from "../AccountNoteScreen";
import { providerRequest, providerRequests } from "./requestFixture";

vi.mock("@/lib/api/myNotes", () => ({ getMyNote: vi.fn(), getMyNoteDocumentFile: vi.fn(), getMyNoteDocumentWords: vi.fn() }));
vi.mock("@/components/shared/pdf-view/pdfjs", () => ({ openPdf: vi.fn() }));
vi.mock("next/link", () => ({
  default: ({ href, children, ...rest }: AnchorHTMLAttributes<HTMLAnchorElement> & { href: string; children: ReactNode }) => (
    <a href={href} {...rest}>
      {children}
    </a>
  ),
}));

const PROVIDER: User = { ...CODER, name: "Elena Varga", role: "provider", practices: [{ id: "practice-1", name: "Lakeside Primary Care", role: "provider" }] };
const LEVEL_QUOTE = "Hypertension above goal";
const QUESTION_QUOTE = "Knee pain on both sides";
const UNQUOTED = "Copied forward from the visit before, with the same plan and the same follow up in two weeks";
const NOTE = `${LEVEL_QUOTE} today.\n${QUESTION_QUOTE}.\n${UNQUOTED}.`;
const TEXTS = [{ revision: 1, source: "document" as const, text: NOTE }];
const PDF_PAGE = page(
  run(`${LEVEL_QUOTE} today.`, 50, 700, { endsLine: true }),
  run(`${QUESTION_QUOTE}.`, 50, 686, { endsLine: true }),
  run(`${UNQUOTED}.`, 50, 672, { endsLine: true }),
);
const CHANGE: LevelChangeView = { billed: "99215", approved: "99214", shown: "Billed level: 99215", direction: "lower", answers: ["accept", "addendum"], steps: ["99213", "99214", "99215"] };
const QUESTIONS = providerRequest({
  texts: TEXTS,
  questions: [{ key: "dx:M17.0", text: "Which knee?", topic: null, context: [QUESTION_QUOTE], options: ["Both knees", "Other"] }],
});
const LEVEL = providerRequest({
  id: "level-1",
  purpose: "level_change",
  texts: TEXTS,
  questions: [],
  level_change: CHANGE,
  level_rows: [{ element: "problems", needed: "High", shown: "Moderate", met: false, quotes: [LEVEL_QUOTE] }],
});

function highlightsIn(element: HTMLElement): Element[] {
  return [...element.querySelectorAll(".hl-ok, .hl-warn, .hl-bad")];
}

describe("the original PDF on a provider's note page", () => {
  beforeEach(() => {
    vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue(null);
    window.localStorage.clear();
    setSession({ access_token: "token", user: PROVIDER });
    vi.mocked(getMyNote).mockResolvedValue(providerRequests([QUESTIONS, LEVEL]));
    vi.mocked(getMyNoteDocumentFile).mockResolvedValue(new ArrayBuffer(8));
    vi.mocked(openPdf).mockImplementation(fakePdf([PDF_PAGE]).open);
  });

  afterEach(() => {
    clearSession();
    vi.resetAllMocks();
  });

  it("opens on the PDF beside the questions and marks only the quotes the provider is shown", async () => {
    const user = userEvent.setup();
    render(<AccountNoteScreen noteId="note-1" />);
    const note = await screen.findByRole("region", { name: "Your note" });

    expect(await within(note).findByRole("img", { name: "Page 1 of 1" })).toBeInTheDocument();
    expect(getMyNoteDocumentFile).toHaveBeenCalledWith("note-1", expect.any(AbortSignal));
    expect(within(note).getByRole("radio", { name: "PDF" })).toBeChecked();
    const pages = within(note).getByRole("region", { name: "PDF pages" });
    await waitFor(() => expect(highlightsIn(pages)).toHaveLength(2));
    expect(within(note).queryByText(/could not be placed/)).not.toBeInTheDocument();
    expect(within(note).getByRole("button", { name: "Open in new tab" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Open PDF" })).not.toBeInTheDocument();
    expect(screen.getAllByRole("region", { name: /^Visit (?!level)/ })).toHaveLength(2);
    expect(screen.queryByRole("article", { name: "Your note", hidden: true })).not.toBeInTheDocument();

    await user.click(within(note).getByRole("radio", { name: "Text" }));

    expect(within(note).queryByRole("region", { name: "PDF pages" })).not.toBeInTheDocument();
    expect(highlightsIn(note).map((mark) => mark.textContent)).toEqual([LEVEL_QUOTE, QUESTION_QUOTE]);
    expect(getMyNoteDocumentFile).toHaveBeenCalledTimes(1);
  });

  it("falls back to the text with an alert when the PDF cannot be fetched", async () => {
    vi.mocked(getMyNoteDocumentFile).mockRejectedValue(new Error("offline"));
    render(<AccountNoteScreen noteId="note-1" />);
    const note = await screen.findByRole("region", { name: "Your note" });

    expect(await within(note).findByText("The PDF could not be shown.")).toBeInTheDocument();
    expect(within(note).getByRole("radio", { name: "Text" })).toBeChecked();
    expect(highlightsIn(note).map((mark) => mark.textContent)).toEqual([LEVEL_QUOTE, QUESTION_QUOTE]);
  });
});
