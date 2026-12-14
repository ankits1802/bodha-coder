import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { AnchorHTMLAttributes, ReactNode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { NOTE_VIEW_KEY } from "@/components/shared/note-pdf/useNoteView";
import { CODER } from "@/features/queue/__tests__/fixtures";
import { answerMyLevel, getMyNote } from "@/lib/api/myNotes";
import { answerLevelChange } from "@/lib/api/respond";
import type { LevelChangeView, User } from "@/lib/api/types";
import { clearSession, setSession } from "@/lib/session/store";
import { AccountNoteScreen } from "../AccountNoteScreen";
import { providerRequest, providerRequests } from "./requestFixture";

vi.mock("@/lib/api/myNotes", () => ({ getMyNote: vi.fn(), getMyNoteDocumentFile: vi.fn(), getMyNoteDocumentWords: vi.fn(), answerMyLevel: vi.fn() }));
vi.mock("@/lib/api/respond", () => ({ answerLevelChange: vi.fn() }));
vi.mock("next/link", () => ({
  default: ({ href, children, ...rest }: AnchorHTMLAttributes<HTMLAnchorElement> & { href: string; children: ReactNode }) => (
    <a href={href} {...rest}>
      {children}
    </a>
  ),
}));

const WORDING = "I reviewed the billed and approved visit levels and the evidence shown";
const PROVIDER: User = { ...CODER, name: "Elena Varga", role: "provider", practices: [{ id: "practice-1", name: "Lakeside Primary Care", role: "provider" }] };
const CHANGE: LevelChangeView = {
  billed: "99215",
  approved: "99214",
  shown: "Visit of 25 Nov 2026\nBilled level: 99215\nApproved level: 99214",
  direction: "lower",
  answers: ["accept", "addendum"],
  steps: ["99213", "99214", "99215"],
};
const LEVEL = providerRequest({
  id: "level-1",
  purpose: "level_change",
  attestation: WORDING,
  level_change: CHANGE,
  level_rows: [{ element: "problems", needed: "High", shown: "Moderate", met: false, quotes: ["Hypertension above goal"] }],
  fixes: [{ kind: "visit_level", text: null, element: "problems", section: "missing" }],
});

describe("a provider's note page when signed in", () => {
  beforeEach(() => {
    vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue(null);
    window.localStorage.setItem(NOTE_VIEW_KEY, "text");
    setSession({ access_token: "token", user: PROVIDER });
    vi.mocked(getMyNote).mockResolvedValue(providerRequests([LEVEL]));
    vi.mocked(answerMyLevel).mockResolvedValue({ status: "answered", answer: "accept" });
  });

  afterEach(() => {
    clearSession();
    window.localStorage.clear();
    vi.resetAllMocks();
  });

  it("shows what the billed level needs and answers through the account, never the link", async () => {
    const user = userEvent.setup();
    render(<AccountNoteScreen noteId="note-1" />);

    expect(await screen.findByRole("region", { name: "What the billed level needs and what the note shows" })).toHaveTextContent(
      "Needs High · Note shows Moderate",
    );
    expect(getMyNote).toHaveBeenCalledWith("note-1");
    const fixes = screen.getByRole("region", { name: "What to fix" });
    expect(within(fixes).getByText("Each problem you addressed and its status")).toBeInTheDocument();
    expect(within(fixes).getByText("Visit level")).toBeInTheDocument();
    expect(screen.getByRole("list", { name: "Visit levels" })).toHaveTextContent("99214Supported");
    expect(screen.getByRole("link", { name: "My notes" })).toHaveAttribute("href", "/my-notes");
    await user.click(screen.getByRole("radio", { name: "Accept 99214" }));
    await user.click(screen.getByRole("checkbox", { name: WORDING }));
    await user.click(screen.getByRole("button", { name: "Send" }));

    await waitFor(() => expect(answerMyLevel).toHaveBeenCalledTimes(1));
    expect(answerMyLevel).toHaveBeenCalledWith({
      answer: "accept",
      comment: null,
      confirmed: true,
      attestation: WORDING,
      signature_id: null,
      remember_signature: false,
      request_id: "level-1",
    });
    expect(answerLevelChange).not.toHaveBeenCalled();
    expect(await screen.findByText("Level accepted")).toBeInTheDocument();
  });

  it("says nothing needs the provider once the note has gone back to the practice", async () => {
    vi.mocked(getMyNote).mockResolvedValue(null);
    render(<AccountNoteScreen noteId="note-1" />);
    expect(await screen.findByText("Nothing on this note needs you now.")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "My notes" })).toHaveAttribute("href", "/my-notes");
  });

  it("is not open to staff", () => {
    setSession({ access_token: "token", user: CODER });
    render(<AccountNoteScreen noteId="note-1" />);
    expect(getMyNote).not.toHaveBeenCalled();
  });
});
