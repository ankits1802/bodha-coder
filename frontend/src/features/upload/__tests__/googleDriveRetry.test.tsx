import { render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { pause } from "../uploadRetry";
import { PDF, PICKER, bytes, driveError, installGoogle, pickedDocs, removeGoogle } from "./googleDriveFakes";
import { held } from "./uploadFixtures";
import { DriveHarness as Harness, answerInTurn, answerWith, fetchMock, pressDrive, requestsTo } from "./googleDriveHarness";
import { serveDrive } from "./googleDriveServer";

vi.mock("@/lib/errorReports/client", () => ({ reportError: vi.fn() }));
vi.mock("@/lib/api/drive");
vi.mock("../uploadRetry", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../uploadRetry")>()),
  pause: vi.fn(async () => undefined),
}));

const NOTE = "2026-10-02 - SYNTHETIC PATIENT - 99309.pdf";

function download(id: string): string {
  return `https://www.googleapis.com/drive/v3/files/${id}?alt=media&supportsAllDrives=true`;
}

function times(count: number, answer: () => Response): Response[] {
  return Array.from({ length: count }, answer);
}

beforeEach(() => {
  fetchMock.mockReset();
  vi.mocked(pause).mockClear();
  vi.stubGlobal("fetch", fetchMock);
  serveDrive();
});

afterEach(() => {
  vi.unstubAllGlobals();
  removeGoogle();
});

describe("Google Drive's busy answers", () => {
  it("asks again after a rate limit or a server error, waiting 1, 2 then 4 seconds", async () => {
    installGoogle({ picked: pickedDocs({ id: "pdf-1", name: NOTE, mimeType: PDF }) });
    answerWith({ [download("pdf-1")]: answerInTurn([driveError(429, "rateLimitExceeded"), driveError(503), driveError(403, "userRateLimitExceeded"), bytes("%PDF")]) });
    const onFiles = vi.fn();
    render(<Harness picker={PICKER} onFiles={onFiles} />);

    await pressDrive();

    await waitFor(() => expect(onFiles).toHaveBeenCalledTimes(1));
    expect((onFiles.mock.calls[0]?.[0] ?? []).map((file: File) => file.name)).toEqual([NOTE]);
    expect(requestsTo(download("pdf-1"))).toBe(4);
    expect(vi.mocked(pause).mock.calls.map(([milliseconds]) => milliseconds)).toEqual([1_000, 2_000, 4_000]);
  });

  it("calls a rate limit that outlasts four tries busy, a refused file refused at once, and a server that keeps failing a failure", async () => {
    installGoogle({
      picked: pickedDocs(
        { id: "busy-1", name: "busy.pdf", mimeType: PDF },
        { id: "locked-1", name: "locked.pdf", mimeType: PDF },
        { id: "down-1", name: "down.pdf", mimeType: PDF },
      ),
    });
    answerWith({
      [download("busy-1")]: answerInTurn(times(4, () => driveError(403, "rateLimitExceeded"))),
      [download("locked-1")]: answerInTurn([driveError(403, "appNotAuthorizedToFile")]),
      [download("down-1")]: answerInTurn(times(4, () => driveError(500))),
    });
    render(<Harness picker={PICKER} onFiles={vi.fn()} />);

    await pressDrive();

    expect(await screen.findByText("busy.pdf · Google Drive is busy, try again")).toBeInTheDocument();
    expect(screen.getByText("locked.pdf · Google Drive refused access")).toBeInTheDocument();
    expect(screen.getByText("down.pdf · Could not be fetched from Google Drive")).toBeInTheDocument();
    expect([requestsTo(download("busy-1")), requestsTo(download("locked-1")), requestsTo(download("down-1"))]).toEqual([4, 1, 4]);
  });
});

describe("leaving the page during a Google Drive import", () => {
  it("cancels the downloads in flight and starts no more", async () => {
    const ids = ["one", "two", "three", "four", "five", "six"];
    installGoogle({ picked: pickedDocs(...ids.map((id) => ({ id, name: `${id}.pdf`, mimeType: PDF }))) });
    const answers = held();
    const later = async () => {
      await answers.wait;
      return bytes("%PDF");
    };
    answerWith(Object.fromEntries(ids.map((id) => [download(id), later])));
    const onFiles = vi.fn();
    const { unmount } = render(<Harness picker={PICKER} onFiles={onFiles} />);
    await pressDrive();
    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(4));

    unmount();
    answers.release();
    await new Promise((resolve) => setTimeout(resolve, 0));

    expect(fetchMock).toHaveBeenCalledTimes(4);
    expect(fetchMock.mock.calls.map(([, init]) => init?.signal?.aborted)).toEqual([true, true, true, true]);
    expect(onFiles).not.toHaveBeenCalled();
  });
});
