import { act, renderHook } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "@/lib/api/errors";
import { uploadNotes } from "@/lib/api/uploads";
import { WORKING_EVENT } from "@/lib/session/idle";
import { newEntry, type UploadEntry } from "../uploadEntries";
import { useUploadSending, type SendOutcome } from "../useUploadSending";
import { acceptedAll, held } from "./uploadFixtures";

vi.mock("@/lib/api/uploads", async (original) => ({ ...(await original<typeof import("@/lib/api/uploads")>()), uploadNotes: vi.fn() }));

const VISIT = "Established patient";

function entry(index: number): UploadEntry {
  const file = new File([`%PDF ${index}`], `visit-${index}.pdf`, { type: "application/pdf" });
  return { ...newEntry(file, `file-${index}`), providerId: "prov-a", serviceDate: "2026-01-01", placeCode: "11", billed: "99213", pageOne: "read" };
}

const DAY = Array.from({ length: 30 }, (_, index) => entry(index));

beforeEach(() => {
  vi.mocked(uploadNotes).mockReset();
});

describe("useUploadSending", () => {
  it("counts on from the notes already sent when sending starts again after a stop, in the same upload run", async () => {
    const send = vi.mocked(uploadNotes);
    send.mockImplementationOnce(async (form) => acceptedAll(form)).mockRejectedValueOnce(new ApiError(422, "invalid", "visit-27.pdf is not a PDF"));
    const { result } = renderHook(() => useUploadSending(vi.fn()));
    await act(async () => {
      await result.current.send(VISIT, DAY);
    });
    expect(result.current.error).toBe("Visit-27.pdf is not a PDF");

    const later = held();
    send.mockImplementationOnce(async (form) => {
      await later.wait;
      return acceptedAll(form);
    });
    let finished: Promise<SendOutcome> = Promise.resolve({ complete: false, sent: null });
    act(() => {
      finished = result.current.send(VISIT, DAY.slice(25));
    });
    expect(result.current.progress).toEqual({ sent: 25, total: 30 });
    await act(async () => {
      later.release();
      await finished;
    });

    expect((await finished).sent?.accepted).toHaveLength(30);
    const runs = send.mock.calls.map(([form]) => form.get("upload_run"));
    expect(runs).toHaveLength(3);
    expect(new Set(runs).size).toBe(1);
    expect(String(runs[0])).toMatch(/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/);
  });

  it("tells the idle timer the page is working each time a request is answered", async () => {
    vi.mocked(uploadNotes).mockImplementation(async (form) => acceptedAll(form));
    const working = vi.fn();
    window.addEventListener(WORKING_EVENT, working);
    const { result } = renderHook(() => useUploadSending(vi.fn()));
    await act(async () => {
      await result.current.send(VISIT, DAY);
    });
    window.removeEventListener(WORKING_EVENT, working);
    expect(working).toHaveBeenCalledTimes(2);
  });

  it("sends nothing more once the upload screen has gone", async () => {
    const first = held();
    const send = vi.mocked(uploadNotes).mockImplementation(async (form) => {
      await first.wait;
      return acceptedAll(form);
    });
    const { result, unmount } = renderHook(() => useUploadSending(vi.fn()));
    let finished: Promise<SendOutcome> = Promise.resolve({ complete: true, sent: null });
    act(() => {
      finished = result.current.send(VISIT, DAY);
    });
    unmount();
    first.release();

    await expect(finished).resolves.toMatchObject({ complete: false });
    expect(send).toHaveBeenCalledTimes(1);
  });
});
