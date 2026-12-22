import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { decideCompliance } from "@/lib/api/notes";
import { CaseActions } from "../components/CaseActions";

vi.mock("@/lib/api/notes", () => ({ decideCompliance: vi.fn() }));

describe("a compliance case's actions", () => {
  it("opens the note in the compliance lane", () => {
    render(<CaseActions noteId="note 1" facts={null} claimVersion={null} canDecide={false} onDecided={vi.fn()} />);

    expect(screen.getByRole("link", { name: "Open note" })).toHaveAttribute("href", "/notes/note%201?lane=compliance");
  });

  it("confirms the claim that is on the screen", async () => {
    vi.mocked(decideCompliance).mockResolvedValue({ status: "approved" } as never);
    const onDecided = vi.fn();
    const facts = { billed: "99215", supported: "99213", inTheNote: [], flagReason: null, flaggedBy: null, risks: [] };
    render(<CaseActions noteId="note-1" facts={facts} claimVersion="claim-1" canDecide onDecided={onDecided} />);

    await userEvent.click(screen.getByRole("button", { name: "Confirm 99213" }));

    expect(decideCompliance).toHaveBeenCalledWith("note-1", "confirm", null, "claim-1");
    expect(onDecided).toHaveBeenCalledOnce();
  });
});
