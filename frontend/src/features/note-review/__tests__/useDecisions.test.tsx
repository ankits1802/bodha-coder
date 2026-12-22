import { act, renderHook } from "@testing-library/react";
import { useState } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "@/lib/api/errors";
import { getNote, saveDecisions } from "@/lib/api/notes";
import type { NoteDetail } from "@/lib/api/types";
import { afterDecisions } from "../decisionGate";
import type { ReviewActions } from "../useReviewActions";
import { useDecisions } from "../useDecisions";
import { finding, noteDetail } from "./fixtures";

vi.mock("@/lib/api/notes", () => ({ saveDecisions: vi.fn(), getNote: vi.fn() }));

const UNSUPPORTED = finding({ key: "dx:E11.9", action: "remove", choice: "accept", default_choice: "accept", allowed: ["accept", "keep"] });
const OPENED = noteDetail([UNSUPPORTED]);
const ON_SERVER = noteDetail([UNSUPPORTED], { claim: [{ code: "99213" }] } as never);

function useReview(initial: NoteDetail) {
  const [detail, setDetail] = useState(initial);
  return { detail, decisions: useDecisions(detail, setDetail) };
}

function actionsWith(approve: () => Promise<void>, decideCompliance: ReviewActions["decideCompliance"]): ReviewActions {
  return { approve, decideCompliance } as unknown as ReviewActions;
}

describe("saving decisions before approval", () => {
  beforeEach(() => vi.resetAllMocks());

  it("refuses approval when a decision failed to save, and shows the server's copy instead of the one first opened", async () => {
    vi.mocked(saveDecisions).mockRejectedValue(new ApiError(503, "unavailable", "Service unavailable"));
    vi.mocked(getNote).mockResolvedValue(ON_SERVER);
    const { result } = renderHook(() => useReview(OPENED));

    act(() => result.current.decisions.choose(UNSUPPORTED, "keep"));
    expect(result.current.detail.findings[0]?.choice).toBe("keep");
    let stored = true;
    await act(async () => {
      stored = await result.current.decisions.saved();
    });

    expect(stored).toBe(false);
    expect(getNote).toHaveBeenCalledWith("note-1");
    expect(result.current.detail).toBe(ON_SERVER);
    expect(result.current.decisions.error).toBe("Service unavailable");
    await expect(result.current.decisions.saved()).resolves.toBe(true);
  });

  it("approves and confirms only once every decision has saved", async () => {
    const approve = vi.fn(() => Promise.resolve());
    const decide = vi.fn(() => Promise.resolve({ ok: true as const, value: undefined }));
    const failing = afterDecisions(actionsWith(approve, decide as never), { saved: () => Promise.resolve(false), claimVersion: () => "claim-1" });
    await failing.approve();
    await expect(failing.decideCompliance("confirm", null)).resolves.toEqual({ ok: false, error: "A decision did not save. Check it and try again." });
    expect(approve).not.toHaveBeenCalled();
    expect(decide).not.toHaveBeenCalled();

    const saved = afterDecisions(actionsWith(approve, decide as never), { saved: () => Promise.resolve(true), claimVersion: () => "claim-1" });
    await saved.approve();
    await saved.decideCompliance("confirm", null);
    expect(approve).toHaveBeenCalledExactlyOnceWith("claim-1");
    expect(decide).toHaveBeenCalledWith("confirm", null, "claim-1");
  });

  it("names the reading on screen with each choice and approves the claim the server last returned", async () => {
    const after = noteDetail([UNSUPPORTED], { claim_version: "claim-2" });
    vi.mocked(saveDecisions).mockResolvedValue(after);
    const { result } = renderHook(() => useReview(OPENED));
    expect(result.current.decisions.claimVersion()).toBe("claim-1");

    act(() => result.current.decisions.choose(UNSUPPORTED, "keep"));
    await act(async () => void (await result.current.decisions.saved()));

    expect(saveDecisions).toHaveBeenCalledWith("note-1", { "dx:E11.9": "keep" }, {}, OPENED.analysis?.id ?? null);
    expect(result.current.decisions.claimVersion()).toBe("claim-2");
  });
});
