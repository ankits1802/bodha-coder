import { render, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { mintDriveToken } from "@/lib/api/drive";
import { PDF, PICKER, TOKEN, bytes, driveError, installGoogle, pickedDocs, removeGoogle } from "./googleDriveFakes";
import { DriveHarness as Harness, answerInTurn, answerWith, fetchMock, pressDrive } from "./googleDriveHarness";
import { LIFETIME_SECONDS, serveDrive } from "./googleDriveServer";

vi.mock("@/lib/errorReports/client", () => ({ reportError: vi.fn() }));
vi.mock("@/lib/api/drive");

const LATER_TOKEN = "synthetic-drive-token-later";
const START = Date.UTC(2026, 11, 16, 9, 0, 0);
const FIFTY_SIX_MINUTES = 56 * 60_000;
const IDS = ["pdf-1", "pdf-2", "pdf-3", "pdf-4", "pdf-5"];

function download(id: string): string {
  return `https://www.googleapis.com/drive/v3/files/${id}?alt=media&supportsAllDrives=true`;
}

function bearersFor(url: string): unknown[] {
  return fetchMock.mock.calls.filter(([input]) => String(input) === url).map(([, init]) => (init?.headers as Record<string, string>).Authorization);
}

function mintsInTurn(): void {
  vi.mocked(mintDriveToken)
    .mockResolvedValueOnce({ access_token: TOKEN, expires_in: LIFETIME_SECONDS })
    .mockResolvedValueOnce({ access_token: LATER_TOKEN, expires_in: LIFETIME_SECONDS });
}

beforeEach(() => {
  fetchMock.mockReset();
  vi.stubGlobal("fetch", fetchMock);
  serveDrive();
});

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
  removeGoogle();
});

describe("Google Drive tokens during a long run", () => {
  it("mints a new token from the server when the first is about to expire in the middle of the downloads", async () => {
    vi.useFakeTimers({ toFake: ["Date"], now: START });
    mintsInTurn();
    installGoogle({ picked: pickedDocs(...IDS.map((id) => ({ id, name: `${id}.pdf`, mimeType: PDF }))) });
    const held: (() => void)[] = [];
    const hold = () => new Promise<Response>((resolve) => held.push(() => resolve(bytes("%PDF"))));
    answerWith(Object.fromEntries(IDS.map((id, index) => [download(id), index < 4 ? hold : () => bytes("%PDF")])));
    const onFiles = vi.fn();
    render(<Harness picker={PICKER} onFiles={onFiles} />);

    await pressDrive();
    await waitFor(() => expect(held).toHaveLength(4));
    vi.setSystemTime(START + FIFTY_SIX_MINUTES);
    held.forEach((release) => release());

    await waitFor(() => expect(onFiles).toHaveBeenCalledTimes(1));
    expect((onFiles.mock.calls[0]?.[0] ?? []).map((file: File) => file.name)).toEqual(IDS.map((id) => `${id}.pdf`));
    expect(mintDriveToken).toHaveBeenCalledTimes(2);
    expect(bearersFor(download("pdf-1"))).toEqual([`Bearer ${TOKEN}`]);
    expect(bearersFor(download("pdf-5"))).toEqual([`Bearer ${LATER_TOKEN}`]);
  });

  it("takes a new token and tries once more when Google Drive refuses the one it has", async () => {
    mintsInTurn();
    installGoogle({ picked: pickedDocs({ id: "pdf-1", name: "pdf-1.pdf", mimeType: PDF }) });
    answerWith({ [download("pdf-1")]: answerInTurn([driveError(401), bytes("%PDF")]) });
    const onFiles = vi.fn();
    render(<Harness picker={PICKER} onFiles={onFiles} />);

    await pressDrive();

    await waitFor(() => expect(onFiles).toHaveBeenCalledTimes(1));
    expect(bearersFor(download("pdf-1"))).toEqual([`Bearer ${TOKEN}`, `Bearer ${LATER_TOKEN}`]);
    expect(mintDriveToken).toHaveBeenCalledTimes(2);
  });
});
