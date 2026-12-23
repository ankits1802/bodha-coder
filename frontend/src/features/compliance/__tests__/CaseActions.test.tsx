import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { ApiError } from "@/lib/api/errors";
import { decideCompliance } from "@/lib/api/notes";
import { CaseActions } from "../components/CaseActions";

vi.mock("@/lib/api/notes", () => ({ decideCompliance: vi.fn() }));

const FACTS = { billed: "99215", supported: "99213", inTheNote: [], flagReason: null, flaggedBy: null, risks: [] };

describe("a compliance case's actions", () => {
  it("opens the note in the compliance lane", () => {
    render(<CaseActions noteId="note 1" facts={null} claimVersion={null} canDecide={false} onDecided={vi.fn()} />);

    expect(screen.getByRole("link", { name: "Open note" })).toHaveAttribute("href", "/notes/note%201?lane=compliance");
  });

  it("confirms the claim that is on the screen", async () => {
    vi.mocked(decideCompliance).mockResolvedValue({ status: "approved" } as never);
    const onDecided = vi.fn();
    render(<CaseActions noteId="note-1" facts={FACTS} claimVersion="claim-1" canDecide onDecided={onDecided} />);

    await userEvent.click(screen.getByRole("button", { name: "Confirm 99213" }));

    expect(decideCompliance).toHaveBeenCalledWith("note-1", "confirm", null, "claim-1");
    expect(onDecided).toHaveBeenCalledOnce();
  });

  it("asks a person without a signature to add one instead of refusing", async () => {
    vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue(null);
    vi.mocked(decideCompliance).mockRejectedValue(new ApiError(409, "signature_required", "add your signature before approving"));
    const onRefused = vi.fn();
    render(<CaseActions noteId="note-1" facts={FACTS} claimVersion="claim-1" canDecide onDecided={vi.fn()} onRefused={onRefused} />);

    await userEvent.click(screen.getByRole("button", { name: "Confirm 99213" }));

    expect(await screen.findByRole("heading", { name: "Add Your Signature" })).toBeInTheDocument();
    expect(onRefused).not.toHaveBeenCalled();
  });

  it("loads the claim again when it changed meanwhile, and keeps saying why", async () => {
    vi.mocked(decideCompliance).mockRejectedValue(new ApiError(409, "conflict", "the claim changed; look at it again"));
    const onRefused = vi.fn();
    render(<CaseActions noteId="note-1" facts={FACTS} claimVersion="claim-1" canDecide onDecided={vi.fn()} onRefused={onRefused} />);

    await userEvent.click(screen.getByRole("button", { name: "Confirm 99213" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("The claim changed; look at it again");
    expect(onRefused).toHaveBeenCalledTimes(1);
  });
});
