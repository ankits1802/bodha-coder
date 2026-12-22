import { act, renderHook } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "@/lib/api/errors";
import { uploadNotes } from "@/lib/api/uploads";
import { WORKING_EVENT } from "@/lib/session/idle";
import { PROJECT_CLOSED, useUploadSending, type SendOutcome } from "../useUploadSending";
import { acceptedAll, held, sendableEntry } from "./uploadFixtures";

vi.mock("@/lib/api/uploads", async (original) => ({ ...(await original<typeof import("@/lib/api/uploads")>()), uploadNotes: vi.fn() }));

const VISIT = "Established patient";

const DAY = Array.from({ length: 30 }, (_, index) => sendableEntry(index));

beforeEach(() => {
  vi.mocked(uploadNotes).mockReset();
});

describe("useUploadSending", () => {
  it("counts on from the notes already sent when sending starts again after a stop, in the same upload run", async () => {
    const send = vi.mocked(uploadNotes);
    send.mockImplementationOnce(async (form) => acceptedAll(form)).mockRejectedValueOnce(new ApiError(409, "conflict", "the upload run was closed"));
    const { result } = renderHook(() => useUploadSending(vi.fn(), vi.fn()));
    await act(async () => {
      await result.current.send(VISIT, DAY);
    });
    expect(result.current.error).toBe("The upload run was closed");
    expect(result.current.closed).toBe(false);

    const later = held();
    send.mockImplementationOnce(async (form) => {
      await later.wait;
      return acceptedAll(form);
    });
    let finished: Promise<SendOutcome> = Promise.resolve({ complete: false, sent: null, refused: [] });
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

  it("marks the project closed when the server refuses a send because the project was closed while files went up", async () => {
    vi.mocked(uploadNotes)
      .mockImplementationOnce(async (form) => acceptedAll(form))
      .mockRejectedValueOnce(new ApiError(409, PROJECT_CLOSED, "this project is closed; start a new project to read more notes"));
    const { result } = renderHook(() => useUploadSending(vi.fn(), vi.fn()));
    let outcome: SendOutcome = { complete: true, sent: null, refused: [] };

    await act(async () => {
      outcome = await result.current.send(VISIT, DAY, { projectId: "project-1" });
    });

    expect([outcome.complete, outcome.sent?.accepted.length, result.current.closed]).toEqual([false, 25, true]);
  });

  it("tells the idle timer the page is working each time a request is answered", async () => {
    vi.mocked(uploadNotes).mockImplementation(async (form) => acceptedAll(form));
    const working = vi.fn();
    window.addEventListener(WORKING_EVENT, working);
    const { result } = renderHook(() => useUploadSending(vi.fn(), vi.fn()));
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
    const { result, unmount } = renderHook(() => useUploadSending(vi.fn(), vi.fn()));
    let finished: Promise<SendOutcome> = Promise.resolve({ complete: true, sent: null, refused: [] });
    act(() => {
      finished = result.current.send(VISIT, DAY);
    });
    unmount();
    first.release();

    await expect(finished).resolves.toMatchObject({ complete: false });
    expect(send).toHaveBeenCalledTimes(1);
  });

  it("leaves out a file the server refused and completes the rest", async () => {
    vi.mocked(uploadNotes).mockImplementation(async (form) => {
      if ((form.getAll("files") as File[]).some((file) => file.name === "visit-3.pdf")) throw new ApiError(422, "invalid", "visit-3.pdf is not a PDF");
      return acceptedAll(form);
    });
    const onSent = vi.fn();
    const onRefused = vi.fn();
    const { result } = renderHook(() => useUploadSending(onSent, onRefused));
    let outcome: SendOutcome = { complete: false, sent: null, refused: [] };
    await act(async () => {
      outcome = await result.current.send(VISIT, DAY.slice(0, 5));
    });
    expect(onRefused).toHaveBeenCalledWith("file-3", "Visit-3.pdf is not a PDF");
    expect(outcome.refused).toEqual([{ name: "visit-3.pdf", reason: "Visit-3.pdf is not a PDF" }]);
    expect(outcome.complete).toBe(true);
    expect(outcome.sent?.accepted).toEqual(["visit-0.pdf", "visit-1.pdf", "visit-2.pdf", "visit-4.pdf"]);
    expect(result.current.error).toBeNull();
  });
});
