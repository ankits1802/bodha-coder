import { render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { reportError } from "@/lib/errorReports/client";
import { folderOf } from "../projectFolders";
import { UPLOAD_TEXT } from "../strings";
import { DOCX, PDF, PICKER, TOKEN, bytes, driveError, installGoogle, pickedDocs, removeGoogle } from "./googleDriveFakes";
import { DriveHarness as Harness, answerWith, driveButton, fetchMock, pressDrive, requestedUrls } from "./googleDriveHarness";
import { serveDrive } from "./googleDriveServer";

vi.mock("@/lib/errorReports/client", () => ({ reportError: vi.fn() }));
vi.mock("@/lib/api/drive");

const NOTE = "2026-10-02 - SYNTHETIC PATIENT - 99309.pdf";
const LIMIT_BYTES = 50 * 1024 * 1024;
const DOWNLOAD_PDF = "https://www.googleapis.com/drive/v3/files/pdf-1?alt=media&supportsAllDrives=true";
const DOWNLOAD_DOCX = "https://www.googleapis.com/drive/v3/files/docx-1?alt=media&supportsAllDrives=true";
const DOWNLOAD_MISSING = "https://www.googleapis.com/drive/v3/files/gone-1?alt=media&supportsAllDrives=true";

function handedOn(onFiles: ReturnType<typeof vi.fn>): File[] {
  return onFiles.mock.calls[0]?.[0] ?? [];
}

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

describe("what a Google Drive pick brings back", () => {
  it("skips what is not a PDF, Word or Google Docs note, or is over the upload limit, before fetching anything, and names each with its reason", async () => {
    installGoogle({
      picked: pickedDocs(
        { id: "pdf-1", name: NOTE, mimeType: PDF, sizeBytes: LIMIT_BYTES },
        { id: "sheet-1", name: "Census", mimeType: "application/vnd.google-apps.spreadsheet" },
        { id: "xlsx-1", name: "Facility census Oct.xlsx", mimeType: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" },
        { id: "scan-1", name: "scan.pdf", mimeType: PDF, sizeBytes: LIMIT_BYTES + 1 },
        { id: "fax-1", name: "fax.pdf", mimeType: PDF, sizeBytes: String(LIMIT_BYTES + 1) },
      ),
    });
    answerWith({ [DOWNLOAD_PDF]: () => bytes("%PDF") });
    const onFiles = vi.fn();
    render(<Harness picker={PICKER} onFiles={onFiles} />);

    await pressDrive();

    await waitFor(() => expect(onFiles).toHaveBeenCalledTimes(1));
    expect(handedOn(onFiles).map((file) => file.name)).toEqual([NOTE]);
    expect(requestedUrls()).toEqual([DOWNLOAD_PDF]);
    expect(screen.getByText("Census · Not PDF, Word or Google Docs")).toBeInTheDocument();
    expect(screen.getByText("Facility census Oct.xlsx · Not PDF, Word or Google Docs")).toBeInTheDocument();
    expect(screen.getByText("scan.pdf · Too large to upload")).toBeInTheDocument();
    expect(screen.getByText("fax.pdf · Too large to upload")).toBeInTheDocument();
  });

  it("counts skipped files by reason past five", async () => {
    const sheets = Array.from({ length: 6 }, (_, index) => ({ id: `xlsx-${index}`, name: `census ${index}.xlsx`, mimeType: "application/vnd.ms-excel" }));
    installGoogle({ picked: pickedDocs(...sheets, { id: "scan-1", name: "scan.pdf", mimeType: PDF, sizeBytes: LIMIT_BYTES + 1 }) });
    render(<Harness picker={PICKER} onFiles={vi.fn()} />);

    await pressDrive();

    expect(await screen.findByText("6 files from Google Drive were skipped, not PDF, Word or Google Docs.")).toBeInTheDocument();
    expect(screen.getByText("1 file from Google Drive was too large to upload.")).toBeInTheDocument();
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("puts every picked file in the one folder Google Drive, with a slash in its Drive name turned into a dash", async () => {
    installGoogle({ picked: pickedDocs({ id: "pdf-1", name: "SYNTHETIC 12/14.pdf", mimeType: PDF }, { id: "docx-1", name: "SYNTHETIC\\back", mimeType: DOCX }) });
    answerWith({ [DOWNLOAD_PDF]: () => bytes("%PDF"), [DOWNLOAD_DOCX]: () => bytes("PK") });
    const onFiles = vi.fn();
    render(<Harness picker={PICKER} onFiles={onFiles} />);

    await pressDrive();

    await waitFor(() => expect(onFiles).toHaveBeenCalledTimes(1));
    const files = handedOn(onFiles);
    expect(files.map((file) => [file.name, file.webkitRelativePath, folderOf(file)])).toEqual([
      ["SYNTHETIC 12-14.pdf", "Google Drive/SYNTHETIC 12-14.pdf", "Google Drive"],
      ["SYNTHETIC-back.docx", "Google Drive/SYNTHETIC-back.docx", "Google Drive"],
    ]);
  });

  it("names each file Google Drive would not give, hands on the rest, and reports each cause once by its status alone", async () => {
    installGoogle({
      picked: pickedDocs(
        { id: "pdf-1", name: NOTE, mimeType: PDF },
        { id: "docx-1", name: "locked.docx", mimeType: DOCX },
        { id: "gone-1", name: "gone.pdf", mimeType: PDF },
      ),
    });
    answerWith({ [DOWNLOAD_PDF]: () => bytes("%PDF"), [DOWNLOAD_DOCX]: () => driveError(403), [DOWNLOAD_MISSING]: () => driveError(404) });
    const onFiles = vi.fn();
    render(<Harness picker={PICKER} onFiles={onFiles} />);

    await pressDrive();

    expect(await screen.findByText("locked.docx · Google Drive refused access")).toBeInTheDocument();
    expect(screen.getByText("gone.pdf · Not found in Google Drive")).toBeInTheDocument();
    expect(handedOn(onFiles).map((file) => file.name)).toEqual([NOTE]);
    expect(requestedUrls().sort()).toEqual([DOWNLOAD_DOCX, DOWNLOAD_MISSING, DOWNLOAD_PDF]);
    const reports = vi.mocked(reportError).mock.calls.map(([error]) => error as Error);
    expect(reports.map((error) => error.name).sort()).toEqual(["GoogleDrive DriveRequestError 403", "GoogleDrive DriveRequestError 404"]);
    const told = reports.map((error) => `${error.name} ${error.message}`).join(" ");
    expect([TOKEN, "locked", "gone", "SYNTHETIC"].filter((word) => told.includes(word))).toEqual([]);
  });

  it("counts the notes fetched while they arrive", async () => {
    installGoogle({ picked: pickedDocs({ id: "pdf-1", name: NOTE, mimeType: PDF }, { id: "docx-1", name: "second.docx", mimeType: DOCX }) });
    let release: () => void = () => undefined;
    const held = new Promise<Response>((resolve) => (release = () => resolve(bytes("PK"))));
    answerWith({ [DOWNLOAD_PDF]: () => bytes("%PDF"), [DOWNLOAD_DOCX]: () => held });
    render(<Harness picker={PICKER} onFiles={vi.fn()} />);

    await pressDrive();

    expect(await screen.findByText("Fetching 1 of 2 from Google Drive")).toBeInTheDocument();
    expect(screen.getByRole("progressbar", { name: "Notes fetched from Google Drive" })).toHaveAttribute("aria-valuenow", "1");
    expect(driveButton()).toHaveAttribute("aria-busy", "true");
    release();
    await waitFor(() => expect(screen.queryByRole("progressbar")).not.toBeInTheDocument());
  });

  it.each([
    ["cancelling the Picker", true, { picked: { action: "cancel" } }],
    ["closing the Google window", false, { picked: pickedDocs(), code: { error: "popup_closed" } }],
    ["refusing Drive access", false, { picked: pickedDocs(), code: { response: { error: "access_denied" } } }],
    ["granting less than Drive files", false, { picked: pickedDocs(), code: { response: { code: "synthetic-code", scope: "openid" } } }],
  ])("changes nothing and reports nothing after %s", async (_case, connected, options) => {
    serveDrive({ connected });
    installGoogle(options);
    const onFiles = vi.fn();
    const label = connected ? UPLOAD_TEXT.drive.choose : UPLOAD_TEXT.drive.connect;
    render(<Harness picker={PICKER} onFiles={onFiles} />);

    await pressDrive(label);

    await waitFor(() => expect(driveButton(label)).not.toHaveAttribute("aria-busy"));
    expect(onFiles).not.toHaveBeenCalled();
    expect(fetchMock).not.toHaveBeenCalled();
    expect(reportError).not.toHaveBeenCalled();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    expect(screen.queryByRole("status")).not.toBeInTheDocument();
  });
});
