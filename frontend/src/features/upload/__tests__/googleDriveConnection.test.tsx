import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { connectDrive, disconnectDrive, mintDriveToken } from "@/lib/api/drive";
import { ApiError } from "@/lib/api/errors";
import { reportError } from "@/lib/errorReports/client";
import { UPLOAD_TEXT } from "../strings";
import { CODE, DRIVE_EMAIL, DRIVE_FILE, PDF, PICKER, TOKEN, bytes, installGoogle, pickedDocs, removeGoogle } from "./googleDriveFakes";
import { DriveHarness as Harness, answerWith, driveButton, fetchMock, pressDrive } from "./googleDriveHarness";
import { serveDrive } from "./googleDriveServer";

vi.mock("@/lib/errorReports/client", () => ({ reportError: vi.fn() }));
vi.mock("@/lib/api/drive");

const words = UPLOAD_TEXT.drive;
const NOTE = "2026-10-02 - SYNTHETIC PATIENT - 99309.pdf";
const DOWNLOAD_PDF = "https://www.googleapis.com/drive/v3/files/pdf-1?alt=media&supportsAllDrives=true";
const CONNECTED_AS = `Connected as ${DRIVE_EMAIL}`;

beforeEach(() => {
  fetchMock.mockReset();
  vi.mocked(reportError).mockClear();
  vi.stubGlobal("fetch", fetchMock);
  serveDrive();
});

afterEach(() => {
  vi.unstubAllGlobals();
  removeGoogle();
});

describe("connecting Google Drive once", () => {
  it("asks for Drive files in one popup, gives the code to the server, names the account and opens the Picker", async () => {
    serveDrive({ connected: false });
    const google = installGoogle({ picked: pickedDocs({ id: "pdf-1", name: NOTE, mimeType: PDF }) });
    answerWith({ [DOWNLOAD_PDF]: () => bytes("%PDF") });
    const onFiles = vi.fn();
    render(<Harness picker={PICKER} onFiles={onFiles} />);

    await pressDrive(words.connect);

    await waitFor(() => expect(onFiles).toHaveBeenCalledTimes(1));
    expect(google.codeConfigs.map((config) => [config.client_id, config.scope, config.include_granted_scopes, config.ux_mode])).toEqual([
      [PICKER.client_id, DRIVE_FILE, false, "popup"],
    ]);
    expect(connectDrive).toHaveBeenCalledWith(CODE);
    expect(google.builders[0]?.calls.token).toBe(TOKEN);
    expect(screen.getByText(CONNECTED_AS)).toBeInTheDocument();
    expect(driveButton(words.choose)).toBeInTheDocument();
  });

  it("opens the Picker straight away once connected, with no Google popup", async () => {
    const google = installGoogle({ picked: null });
    render(<Harness picker={PICKER} onFiles={vi.fn()} />);

    expect(await screen.findByText(CONNECTED_AS)).toBeInTheDocument();
    await pressDrive();

    await waitFor(() => expect(google.builders[0]?.shown).toBe(true));
    expect(google.codeConfigs).toEqual([]);
    expect(connectDrive).not.toHaveBeenCalled();
  });

  it("disconnects and offers to connect again", async () => {
    installGoogle({ picked: null });
    render(<Harness picker={PICKER} onFiles={vi.fn()} />);

    await userEvent.setup().click(await screen.findByRole("button", { name: words.disconnect }));

    expect(await screen.findByRole("button", { name: words.connect })).toBeInTheDocument();
    expect(disconnectDrive).toHaveBeenCalledTimes(1);
    expect(screen.queryByText(CONNECTED_AS)).not.toBeInTheDocument();
    expect(reportError).not.toHaveBeenCalled();
  });

  it("asks to connect again when Google gave no lasting access, without reporting it", async () => {
    serveDrive({ connected: false });
    vi.mocked(connectDrive).mockRejectedValue(new ApiError(409, "drive_consent_again", "Connect Google Drive again"));
    const google = installGoogle({ picked: null });
    render(<Harness picker={PICKER} onFiles={vi.fn()} />);

    await pressDrive(words.connect);

    expect(await screen.findByRole("alert")).toHaveTextContent(words.reconnect);
    expect(driveButton(words.connect)).toBeInTheDocument();
    expect(google.builders).toEqual([]);
    expect(reportError).not.toHaveBeenCalled();
  });

  it("says the Google account is another person's when the server refuses it, without reporting it", async () => {
    serveDrive({ connected: false });
    vi.mocked(connectDrive).mockRejectedValue(new ApiError(409, "drive_account_in_use", "That Google account is connected by another person"));
    const google = installGoogle({ picked: null });
    render(<Harness picker={PICKER} onFiles={vi.fn()} />);

    await pressDrive(words.connect);

    expect(await screen.findByRole("alert")).toHaveTextContent(words.accountInUse);
    expect(driveButton(words.connect)).toBeInTheDocument();
    expect(google.builders).toEqual([]);
    expect(reportError).not.toHaveBeenCalled();
  });

  it("asks to connect again when the server says Google ended the connection", async () => {
    vi.mocked(mintDriveToken).mockRejectedValue(new ApiError(409, "drive_not_connected", "Google Drive is not connected"));
    const google = installGoogle({ picked: null });
    render(<Harness picker={PICKER} onFiles={vi.fn()} />);

    await pressDrive();

    expect(await screen.findByRole("alert")).toHaveTextContent(words.reconnect);
    expect(await screen.findByRole("button", { name: words.connect })).toBeInTheDocument();
    expect(google.builders).toEqual([]);
    expect(reportError).not.toHaveBeenCalled();
  });
});
