import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import type { NoteHeader } from "@/lib/api/types";
import { StatusBanner } from "../components/StatusBanner";

const UNREAD = "Bodha could not read the visit level.";

function header(overrides: Partial<NoteHeader> = {}): NoteHeader {
  return { id: "note-1", status: "ready", lane: "coder", lane_reason: "code_changes", flag_reason: null, voided: null, returned: null, ...overrides } as NoteHeader;
}

function renderBanner(note: NoteHeader, onRetry: (() => void) | null, levelUnread: boolean) {
  render(<StatusBanner note={note} reason={null} onRetry={onRetry} retryPending={false} canRestore={false} onRestored={vi.fn()} levelUnread={levelUnread} />);
}

describe("a note whose visit level was not read", () => {
  it("says so above the findings and reads the note again from the banner", () => {
    const retry = vi.fn();
    renderBanner(header(), retry, true);
    expect(screen.getByText(UNREAD)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Read again" }));
    expect(retry).toHaveBeenCalledTimes(1);
  });

  it("says so without a button to those who may not read notes again", () => {
    renderBanner(header(), null, true);
    expect(screen.getByText(UNREAD)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Read again" })).toBeNull();
  });

  it("says nothing once the note is approved", () => {
    renderBanner(header({ status: "approved" }), vi.fn(), true);
    expect(screen.queryByText(UNREAD)).toBeNull();
  });

  it("says nothing when the visit level was read", () => {
    renderBanner(header(), vi.fn(), false);
    expect(screen.queryByText(UNREAD)).toBeNull();
  });
});
