import { render, screen, within } from "@testing-library/react";
import type { AnchorHTMLAttributes, ReactNode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { CODER } from "@/features/queue/__tests__/fixtures";
import { getMyNotes } from "@/lib/api/myNotes";
import type { MyNoteRow, MyNotes, User } from "@/lib/api/types";
import { clearSession, setSession } from "@/lib/session/store";
import { MyNotesScreen } from "../MyNotesScreen";

vi.mock("@/lib/api/myNotes", () => ({ getMyNotes: vi.fn() }));
vi.mock("next/link", () => ({
  default: ({ href, children, ...rest }: AnchorHTMLAttributes<HTMLAnchorElement> & { href: string; children: ReactNode }) => (
    <a href={href} {...rest}>
      {children}
    </a>
  ),
}));

const PROVIDER: User = { ...CODER, name: "Elena Varga", role: "provider", practices: [{ id: "practice-1", name: "Lakeside Primary Care", role: "provider" }] };

function row(change: Partial<MyNoteRow>): MyNoteRow {
  return {
    request_id: "request-1",
    note_id: "note-1",
    purpose: "questions",
    patient: { name: "Marisol Reyes", age: 67, sex: "female" },
    service_date: "2026-11-25",
    visit_type: "Established patient",
    place_name: "Office",
    questions: 2,
    expires_at: "2026-12-08T15:00:00+00:00",
    answered_at: null,
    ...change,
  };
}

function notes(change: Partial<MyNotes>): MyNotes {
  return { practice_name: "Lakeside Primary Care", provider_name: "Elena Varga, MD", needs_you: [], waiting: [], done_this_month: 0, ...change };
}

describe("MyNotesScreen", () => {
  beforeEach(() => setSession({ access_token: "token", user: PROVIDER }));

  afterEach(() => {
    clearSession();
    vi.mocked(getMyNotes).mockReset();
  });

  it("lists what needs the provider, what waits and the level-correct count, each note a link", async () => {
    const level = row({ request_id: "request-2", note_id: "note-2", purpose: "level_change", questions: 1, service_date: "2026-11-26" });
    const signed = row({ request_id: "request-3", note_id: "note-3", answered_at: "2026-12-04T10:00:00+00:00" });
    vi.mocked(getMyNotes).mockResolvedValue(notes({ needs_you: [row({}), level], waiting: [signed], done_this_month: 42 }));
    render(<MyNotesScreen />);

    const needs = await screen.findByRole("region", { name: "Needs you" });
    expect(within(needs).getByRole("heading", { name: /^Needs you\s*2$/ })).toBeInTheDocument();
    const [first, second] = within(needs).getAllByRole("link");
    expect(first).toHaveAttribute("href", "/my-notes/note-1");
    expect(first).toHaveTextContent("Visit 25 Nov 2026");
    expect(first).toHaveTextContent("Marisol Reyes · 67, female · Established patient · Office");
    expect(first).toHaveTextContent("2 questions");
    expect(first).toHaveTextContent("Answer by");
    expect(second).toHaveTextContent("Visit level");
    const waiting = screen.getByRole("region", { name: "Waiting" });
    expect(within(waiting).getByRole("link")).toHaveTextContent("Being read again");
    expect(within(waiting).getByRole("link")).toHaveTextContent("Signed");
    expect(screen.getByRole("region", { name: "Done this month" })).toHaveTextContent("42");
    expect(screen.getByText("Lakeside Primary Care")).toBeInTheDocument();
  });

  it("says when nothing needs the provider and nothing waits", async () => {
    vi.mocked(getMyNotes).mockResolvedValue(notes({}));
    render(<MyNotesScreen />);
    expect(await screen.findByText("Nothing needs you")).toBeInTheDocument();
    expect(screen.getByText("Nothing waiting")).toBeInTheDocument();
    expect(screen.queryByRole("link")).not.toBeInTheDocument();
  });

  it("shows the loading state and then an error with a retry", async () => {
    vi.mocked(getMyNotes).mockRejectedValue(new Error("Network down"));
    render(<MyNotesScreen />);
    expect(screen.getByText("Loading your notes")).toBeInTheDocument();
    expect(await screen.findByRole("button", { name: "Try again" })).toBeInTheDocument();
  });

  it("is not open to staff", () => {
    setSession({ access_token: "token", user: CODER });
    render(<MyNotesScreen />);
    expect(getMyNotes).not.toHaveBeenCalled();
    expect(screen.getByText("Your role can't open this page.")).toBeInTheDocument();
  });
});
