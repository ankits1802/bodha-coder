import { render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { mintDriveToken } from "@/lib/api/drive";
import { reportError } from "@/lib/errorReports/client";
import { GoogleScriptError, loadGoogle } from "@/lib/googleDrive/googleScripts";
import { UPLOAD_TEXT } from "../strings";
import { PDF, PICKER, bytes, installGoogle, pickedDocs, removeGoogle } from "./googleDriveFakes";
import { DriveHarness as Harness, answerWith, driveButton, fetchMock, pressDrive, requestedUrls } from "./googleDriveHarness";
import { serveDrive } from "./googleDriveServer";

vi.mock("@/lib/errorReports/client", () => ({ reportError: vi.fn() }));
vi.mock("@/lib/api/drive");

const NOTE = "2026-10-02 - SYNTHETIC PATIENT - 99309.pdf";
const SECOND_NOTE = "2026-10-09 - SYNTHETIC PATIENT - 99308.pdf";
const DOWNLOAD_PDF = "https://www.googleapis.com/drive/v3/files/pdf-1?alt=media&supportsAllDrives=true";
const SCRIPTS = ["https://apis.google.com/js/api.js", "https://accounts.google.com/gsi/client"];

function pageScripts(): HTMLScriptElement[] {
  return [...document.head.querySelectorAll("script")];
}

function reportedNames(): string[] {
  return vi.mocked(reportError).mock.calls.map(([error]) => (error as Error).name);
}

beforeEach(() => {
  fetchMock.mockReset();
  vi.mocked(reportError).mockClear();
  vi.stubGlobal("fetch", fetchMock);
  serveDrive();
});

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
  removeGoogle();
});

describe("opening Google Drive", () => {
  it("loads Google's two scripts only when the button is used", async () => {
    answerWith({ [DOWNLOAD_PDF]: () => bytes("%PDF") });
    const onFiles = vi.fn();
    render(<Harness picker={PICKER} onFiles={onFiles} />);
    expect(pageScripts()).toHaveLength(0);

    await pressDrive();

    const scripts = pageScripts();
    expect(scripts.map((script) => script.src)).toEqual(SCRIPTS);
    const google = installGoogle({ picked: pickedDocs({ id: "pdf-1", name: NOTE, mimeType: PDF }) });
    scripts.forEach((script) => script.dispatchEvent(new Event("load")));
    await waitFor(() => expect(onFiles).toHaveBeenCalledTimes(1));
    expect(google.pickerLoads).toBe(1);
  });

  it("takes a Google script that failed out of the page, reports it, and loads it again on the next press", async () => {
    answerWith({ [DOWNLOAD_PDF]: () => bytes("%PDF") });
    const onFiles = vi.fn();
    render(<Harness picker={PICKER} onFiles={onFiles} />);

    await pressDrive();
    pageScripts().forEach((script) => script.dispatchEvent(new Event("error")));

    expect(await screen.findByRole("alert")).toHaveTextContent("Google Drive could not be opened. Try again.");
    expect(pageScripts()).toHaveLength(0);
    expect(reportedNames()).toEqual(["GoogleDrive GoogleScriptError"]);

    await pressDrive();

    expect(pageScripts().map((script) => script.src)).toEqual(SCRIPTS);
    installGoogle({ picked: pickedDocs({ id: "pdf-1", name: NOTE, mimeType: PDF }) });
    pageScripts().forEach((script) => script.dispatchEvent(new Event("load")));
    await waitFor(() => expect(onFiles).toHaveBeenCalledTimes(1));
  });

  it("gives up on a Google script that has not loaded after 20 seconds and takes it out of the page", async () => {
    vi.useFakeTimers({ toFake: ["setTimeout", "clearTimeout"] });
    const loading = loadGoogle().then(
      () => null,
      (error: unknown) => error,
    );
    expect(pageScripts()).toHaveLength(2);

    await vi.advanceTimersByTimeAsync(19_999);
    expect(pageScripts()).toHaveLength(2);

    await vi.advanceTimersByTimeAsync(1);
    expect(await loading).toBeInstanceOf(GoogleScriptError);
    expect(pageScripts()).toHaveLength(0);
  });

  it("frees the button once the Picker shows, and a second press closes a Picker that never answered and opens a new one", async () => {
    const google = installGoogle({ picked: null });
    answerWith({ [DOWNLOAD_PDF]: () => bytes("%PDF") });
    const onFiles = vi.fn();
    render(<Harness picker={PICKER} onFiles={onFiles} />);

    await pressDrive();
    await waitFor(() => expect(google.builders[0]?.shown).toBe(true));
    await waitFor(() => expect(driveButton()).not.toHaveAttribute("aria-busy"));

    await pressDrive();
    await waitFor(() => expect(google.builders[1]?.shown).toBe(true));
    expect(google.builders[0]?.disposed).toBe(true);
    expect(google.builders[1]?.disposed).toBe(false);
    expect(mintDriveToken).toHaveBeenCalledTimes(1);

    google.builders[0]?.answer(pickedDocs({ id: "pdf-2", name: SECOND_NOTE, mimeType: PDF }));
    google.builders[1]?.answer(pickedDocs({ id: "pdf-1", name: NOTE, mimeType: PDF }));

    await waitFor(() => expect(onFiles).toHaveBeenCalledTimes(1));
    expect((onFiles.mock.calls[0]?.[0] ?? []).map((file: File) => file.name)).toEqual([NOTE]);
    expect(requestedUrls()).toEqual([DOWNLOAD_PDF]);
    expect(reportError).not.toHaveBeenCalled();
  });

  it("says so when the Google window cannot open, and reports the error's type", async () => {
    serveDrive({ connected: false });
    installGoogle({ picked: pickedDocs(), code: { error: "popup_failed_to_open" } });
    render(<Harness picker={PICKER} onFiles={vi.fn()} />);

    await pressDrive(UPLOAD_TEXT.drive.connect);

    expect(await screen.findByRole("alert")).toHaveTextContent("The Google window could not open. Allow pop-ups for this site and try again.");
    expect(reportedNames()).toEqual(["GoogleDrive GoogleWindowError"]);
  });

  it("says Google Drive could not be opened when the Picker fails, and reports it", async () => {
    installGoogle({ picked: { action: "error" } });
    render(<Harness picker={PICKER} onFiles={vi.fn()} />);

    await pressDrive();

    expect(await screen.findByRole("alert")).toHaveTextContent("Google Drive could not be opened. Try again.");
    expect(reportedNames()).toEqual(["GoogleDrive GooglePickerError"]);
  });
});
