import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { confirmSeparateVisits } from "@/lib/api/notes";
import type { NoteChangeRecord, SameVisitNote } from "@/lib/api/types";
import { HistoryChanges } from "../components/HistoryChanges";
import { noteDetail } from "./fixtures";
import { renderPanel } from "./panelHarness";

const navigation = vi.hoisted(() => ({ search: "", replace: vi.fn() }));

vi.mock("next/navigation", () => ({
  useSearchParams: () => new URLSearchParams(navigation.search),
  usePathname: () => "/notes/note-1",
  useRouter: () => ({ replace: navigation.replace, push: vi.fn() }),
}));
vi.mock("@/lib/api/notes", () => ({ saveDecisions: vi.fn(), saveBilledCodes: vi.fn(), confirmSeparateVisits: vi.fn(), chooseFix: vi.fn() }));
vi.mock("@/lib/api/defensibility", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/lib/api/defensibility")>()),
  getNoteDay: () => new Promise(() => {}),
}));

const RESCAN: SameVisitNote = { note_id: "note-2", file_name: "scan-0042.pdf", status: "ready", uploaded_at: "2026-12-01T10:00:00Z" };
const REASON = "Morning and evening visits";

function decisionCard(): HTMLElement {
  return screen.getByRole("region", { name: "Needs a decision" });
}

describe("another note of the same visit", () => {
  beforeEach(() => {
    vi.resetAllMocks();
    navigation.search = "";
    Element.prototype.scrollIntoView = vi.fn();
  });

  it("needs a decision on the Overview, naming the other note with a link to it", () => {
    renderPanel([], { same_visits: [RESCAN] });
    expect(decisionCard()).toHaveTextContent("Same visit as scan-0042.pdf");
    expect(within(decisionCard()).getByRole("link", { name: "scan-0042.pdf" })).toHaveAttribute("href", "/notes/note-2");
    expect(screen.getByRole("tab", { name: "Overview, 1 needs a decision" })).toHaveAttribute("aria-selected", "true");
  });

  it("is cleared by separate visits confirmed with a reason, from the note the server returns", async () => {
    vi.mocked(confirmSeparateVisits).mockResolvedValue(noteDetail([]));
    const user = renderPanel([], { same_visits: [RESCAN] });

    await user.click(within(decisionCard()).getByRole("button", { name: "Separate visits, scan-0042.pdf" }));
    const form = screen.getByRole("heading", { name: "Separate visits" }).closest("dialog")?.querySelector("form");
    if (!form) throw new Error("separate visits dialog not open");
    fireEvent.submit(form);
    expect(await screen.findByText("Write at least 3 characters.")).toBeInTheDocument();
    fireEvent.change(screen.getByRole("textbox", { name: "Reason" }), { target: { value: REASON } });
    fireEvent.submit(form);

    await waitFor(() => expect(confirmSeparateVisits).toHaveBeenCalledWith("note-1", "note-2", REASON));
    await waitFor(() => expect(screen.queryByRole("region", { name: "Needs a decision" })).not.toBeInTheDocument());
  });

  it("offers no Separate visits to someone who cannot approve the note", () => {
    renderPanel([], { same_visits: [RESCAN], note: { ...noteDetail([]).note, lane: "compliance" } });
    expect(decisionCard()).toHaveTextContent("Same visit as scan-0042.pdf");
    expect(within(decisionCard()).queryByRole("button")).not.toBeInTheDocument();
  });
});

describe("a separate visits decision in the history", () => {
  it("shows who decided and why without the other note's id", () => {
    const changes: NoteChangeRecord[] = [{ field: "separate_visit", old: null, new: "note-2", reason: REASON, by: "Priya Nair", at: "2026-12-01T10:00:00Z" }];
    render(<HistoryChanges changes={changes} />);
    expect(screen.getByText("Separate visits")).toBeInTheDocument();
    expect(screen.getByText(`${REASON} · by Priya Nair`)).toBeInTheDocument();
    expect(screen.queryByText(/note-2/)).not.toBeInTheDocument();
  });
});
