import { fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { NoteDetail } from "@/lib/api/types";
import { ReviewDialogs, type OpenDialog } from "../components/ReviewDialogs";

vi.mock("../components/AskProviderDialog", () => ({
  AskProviderDialog: ({ onSent }: { onSent: (held: boolean) => void }) => (
    <>
      <button onClick={() => onSent(true)}>send and hold</button>
      <button onClick={() => onSent(false)}>send and keep open</button>
    </>
  ),
}));
vi.mock("@/components/shared/ReasonDialog", () => ({
  ReasonDialog: ({ onDone }: { onDone: () => void }) => <button onClick={onDone}>flag it</button>,
}));

const outcomes = { onChanged: vi.fn(), onMovedOn: vi.fn(), onComplianceDone: vi.fn() };

function show(open: OpenDialog, lane: string): void {
  const detail = { note: { id: "note-1", lane, project: null, provider: { name: "Dr Varga" } } } as unknown as NoteDetail;
  render(
    <ReviewDialogs
      open={open}
      detail={detail}
      questions={[]}
      fixes={[]}
      onClose={vi.fn()}
      gate={{ gated: vi.fn() } as never}
      saved={() => Promise.resolve(true)}
      claimVersion={() => null}
      {...outcomes}
    />,
  );
}

describe("ReviewDialogs", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("moves on once questions that hold the note are sent", () => {
    show("ask", "coder");
    fireEvent.click(screen.getByRole("button", { name: "send and hold" }));
    expect(outcomes.onMovedOn).toHaveBeenCalledWith("Sent to Dr Varga");
    expect(outcomes.onChanged).not.toHaveBeenCalled();
  });

  it("stays on a note that can still be approved", () => {
    show("ask", "coder");
    fireEvent.click(screen.getByRole("button", { name: "send and keep open" }));
    expect(outcomes.onChanged).toHaveBeenCalledOnce();
    expect(outcomes.onMovedOn).not.toHaveBeenCalled();
  });

  it("goes back to Compliance after a question from compliance", () => {
    show("ask", "compliance");
    fireEvent.click(screen.getByRole("button", { name: "send and hold" }));
    expect(outcomes.onComplianceDone).toHaveBeenCalledWith("Sent to the provider");
    expect(outcomes.onMovedOn).not.toHaveBeenCalled();
  });

  it("moves on once a note is flagged", () => {
    show("flag", "coder");
    fireEvent.click(screen.getByRole("button", { name: "flag it" }));
    expect(outcomes.onMovedOn).toHaveBeenCalledWith("Flagged for compliance");
  });
});
