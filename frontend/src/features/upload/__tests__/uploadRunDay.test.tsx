import { act, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { CODER } from "@/features/queue/__tests__/fixtures";
import { ApiError } from "@/lib/api/errors";
import { uploadNotes } from "@/lib/api/uploads";
import { clearSession, setSession } from "@/lib/session/store";
import { useUploadSending, type SendOutcome } from "../useUploadSending";
import { acceptedAll, sendableEntry } from "./uploadFixtures";

vi.mock("@/lib/api/uploads", async (original) => ({ ...(await original<typeof import("@/lib/api/uploads")>()), uploadNotes: vi.fn() }));

const VISIT = "Established patient";
const DAY = Array.from({ length: 30 }, (_, index) => sendableEntry(index));

function runsSent(): unknown[] {
  return vi.mocked(uploadNotes).mock.calls.map(([form]) => form.get("upload_run"));
}

beforeEach(() => {
  vi.mocked(uploadNotes).mockReset();
});

afterEach(() => {
  vi.useRealTimers();
  clearSession();
});

describe("the upload run a send names", () => {
  it("starts a new upload run when a stopped send is sent again after midnight where the practice is", async () => {
    vi.useFakeTimers({ toFake: ["Date"] });
    vi.setSystemTime(new Date("2026-12-15T05:30:00Z"));
    setSession({ access_token: "token", user: CODER });
    const send = vi.mocked(uploadNotes);
    send.mockImplementationOnce(async (form) => acceptedAll(form)).mockRejectedValueOnce(new ApiError(409, "conflict", "the upload was stopped"));
    const { result } = renderHook(() => useUploadSending(vi.fn(), vi.fn()));
    await act(async () => {
      await result.current.send(VISIT, DAY);
    });

    vi.setSystemTime(new Date("2026-12-15T06:30:00Z"));
    send.mockImplementation(async (form) => acceptedAll(form));
    let outcome: SendOutcome = { complete: false, sent: null, refused: [] };
    await act(async () => {
      outcome = await result.current.send(VISIT, DAY.slice(25));
    });

    const [first, stopped, resumed] = runsSent();
    expect(stopped).toBe(first);
    expect(resumed).not.toBe(first);
    expect(outcome.sent?.accepted).toEqual(["visit-25.pdf", "visit-26.pdf", "visit-27.pdf", "visit-28.pdf", "visit-29.pdf"]);
  });

  it("keeps one upload run when a stopped send is sent again later the same day where the practice is", async () => {
    vi.useFakeTimers({ toFake: ["Date"] });
    vi.setSystemTime(new Date("2026-12-15T04:30:00Z"));
    setSession({ access_token: "token", user: CODER });
    const send = vi.mocked(uploadNotes);
    send.mockImplementationOnce(async (form) => acceptedAll(form)).mockRejectedValueOnce(new ApiError(409, "conflict", "the upload was stopped"));
    const { result } = renderHook(() => useUploadSending(vi.fn(), vi.fn()));
    await act(async () => {
      await result.current.send(VISIT, DAY);
    });

    vi.setSystemTime(new Date("2026-12-15T05:59:00Z"));
    send.mockImplementation(async (form) => acceptedAll(form));
    await act(async () => {
      await result.current.send(VISIT, DAY.slice(25));
    });

    expect(new Set(runsSent()).size).toBe(1);
  });

  it("starts a new upload run for the next send once a send has finished", async () => {
    vi.mocked(uploadNotes).mockImplementation(async (form) => acceptedAll(form));
    const { result } = renderHook(() => useUploadSending(vi.fn(), vi.fn()));
    await act(async () => {
      await result.current.send(VISIT, DAY.slice(0, 2));
    });
    await act(async () => {
      await result.current.send(VISIT, DAY.slice(2, 4));
    });

    const [first, second] = runsSent();
    expect(second).not.toBe(first);
  });
});
