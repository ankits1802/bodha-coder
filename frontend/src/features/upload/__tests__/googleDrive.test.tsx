import { render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { mintDriveToken } from "@/lib/api/drive";
import { reportError } from "@/lib/errorReports/client";
import { ProjectFiles } from "../components/ProjectFiles";
import { UPLOAD_TEXT } from "../strings";
import { useGoogleDrive } from "../useGoogleDrive";
import { DOCX, FOLDER, GOOGLE_DOC, MAX_FILE_MB, PDF, PICKER, TOKEN, bytes, installGoogle, pickedDocs, removeGoogle } from "./googleDriveFakes";
import { DriveHarness as Harness, answerWith, fetchMock, pressDrive, requestedUrls } from "./googleDriveHarness";
import { serveDrive } from "./googleDriveServer";

vi.mock("@/lib/errorReports/client", () => ({ reportError: vi.fn() }));
vi.mock("@/lib/api/drive");

const NOTE = "2026-10-02 - SYNTHETIC PATIENT - 99309.pdf";
const WORD_NOTE = "2026-10-06 - SYNTHETIC PATIENT - 99309";
const DOWNLOAD_PDF = "https://www.googleapis.com/drive/v3/files/pdf-1?alt=media&supportsAllDrives=true";
const DOWNLOAD_DOCX = "https://www.googleapis.com/drive/v3/files/docx-1?alt=media&supportsAllDrives=true";
const EXPORT_DOC = "https://www.googleapis.com/drive/v3/files/doc-1/export?mimeType=application%2Fvnd.openxmlformats-officedocument.wordprocessingml.document";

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

describe("Google Drive on the upload screen", () => {
  it("takes a token from the server, opens the Picker on files and folders with only notes and folders selectable, fetches each pick and hands the files on", async () => {
    const google = installGoogle({ picked: pickedDocs({ id: "pdf-1", name: NOTE, mimeType: PDF }, { id: "docx-1", name: WORD_NOTE, mimeType: DOCX }) });
    answerWith({ [DOWNLOAD_PDF]: () => bytes("%PDF-1.7 synthetic"), [DOWNLOAD_DOCX]: () => bytes("PK synthetic") });
    const onFiles = vi.fn();
    render(<Harness picker={PICKER} onFiles={onFiles} />);

    await pressDrive();

    await waitFor(() => expect(onFiles).toHaveBeenCalledTimes(1));
    const files: File[] = onFiles.mock.calls[0]?.[0] ?? [];
    expect(files.map((file) => [file.name, file.type, file.size, file.webkitRelativePath])).toEqual([
      [NOTE, PDF, 18, `Google Drive/${NOTE}`],
      [`${WORD_NOTE}.docx`, DOCX, 12, `Google Drive/${WORD_NOTE}.docx`],
    ]);
    expect(google.codeConfigs).toEqual([]);
    expect(mintDriveToken).toHaveBeenCalledTimes(1);
    const builder = google.builders[0];
    if (!builder) throw new Error("the Picker was never built");
    expect(builder.calls).toEqual({
      appId: "123456789012",
      developerKey: "synthetic-picker-key",
      token: TOKEN,
      origin: window.location.origin,
      title: "Choose visit notes",
      selectable: `${PDF},${DOCX},${GOOGLE_DOC},${FOLDER}`,
    });
    expect(builder.features).toEqual(["multiselectEnabled"]);
    expect(builder.views.map((view) => view.calls)).toEqual([
      { viewId: "all", mode: "list", label: "My Drive", parent: "root", includeFolders: true, selectFolder: true },
      { viewId: "all", mode: "list", label: "Shared with me", ownedByMe: false, selectFolder: true },
      { viewId: "all", mode: "list", label: "Shared drives", enableDrives: true, includeFolders: true, selectFolder: true },
    ]);
    expect(requestedUrls().sort()).toEqual([DOWNLOAD_DOCX, DOWNLOAD_PDF]);
    for (const [, init] of fetchMock.mock.calls) {
      expect(init?.headers).toEqual({ Authorization: `Bearer ${TOKEN}` });
      expect(init?.credentials).toBe("omit");
    }
    expect(reportError).not.toHaveBeenCalled();
  });

  it("brings a Google Docs note in as a Word file exported from Drive", async () => {
    installGoogle({ picked: pickedDocs({ id: "doc-1", name: "SYNTHETIC visit 12-14", mimeType: GOOGLE_DOC }) });
    answerWith({ [EXPORT_DOC]: () => bytes("PK synthetic") });
    const onFiles = vi.fn();
    render(<Harness picker={PICKER} onFiles={onFiles} />);

    await pressDrive();

    await waitFor(() => expect(onFiles).toHaveBeenCalledTimes(1));
    const files: File[] = onFiles.mock.calls[0]?.[0] ?? [];
    expect(files.map((file) => [file.name, file.type, file.size])).toEqual([["SYNTHETIC visit 12-14.docx", DOCX, 12]]);
    expect(requestedUrls()).toEqual([EXPORT_DOC]);
  });

  it("keeps the page from scrolling under the Picker until it is closed", async () => {
    document.documentElement.style.overflow = "";
    const google = installGoogle({ picked: null });
    render(<Harness picker={PICKER} onFiles={vi.fn()} />);

    await pressDrive();

    await waitFor(() => expect(google.builders[0]?.shown).toBe(true));
    expect(document.documentElement.style.overflow).toBe("hidden");
    google.builders[0]?.answer({ action: "cancel" });
    await waitFor(() => expect(document.documentElement.style.overflow).toBe(""));
  });

  it("lets the page scroll again and closes the Picker when the screen goes while it is open", async () => {
    document.documentElement.style.overflow = "";
    const google = installGoogle({ picked: null });
    const { unmount } = render(<Harness picker={PICKER} onFiles={vi.fn()} />);

    await pressDrive();
    await waitFor(() => expect(google.builders[0]?.shown).toBe(true));
    unmount();

    expect(document.documentElement.style.overflow).toBe("");
    expect(google.builders[0]?.disposed).toBe(true);
  });

  it("brings a Google Docs file named like a PDF in as a Word file", async () => {
    installGoogle({ picked: pickedDocs({ id: "doc-1", name: "SYNTHETIC scan.pdf", mimeType: GOOGLE_DOC }) });
    answerWith({ [EXPORT_DOC]: () => bytes("PK synthetic") });
    const onFiles = vi.fn();
    render(<Harness picker={PICKER} onFiles={onFiles} />);

    await pressDrive();

    await waitFor(() => expect(onFiles).toHaveBeenCalledTimes(1));
    const files: File[] = onFiles.mock.calls[0]?.[0] ?? [];
    expect(files.map((file) => [file.name, file.type])).toEqual([["SYNTHETIC scan.pdf.docx", DOCX]]);
  });
});

describe("Google Drive without its settings", () => {
  it("offers no Google Drive button on the upload screen or in a project's notes", () => {
    render(<Harness picker={null} onFiles={vi.fn()} />);
    expect(screen.queryByRole("button", { name: UPLOAD_TEXT.drive.choose })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: UPLOAD_TEXT.drive.connect })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Choose files" })).toBeInTheDocument();
  });

  it("keeps a project's folder and file pickers when the Picker is off", () => {
    function Project() {
      const drive = useGoogleDrive(null, MAX_FILE_MB, vi.fn());
      return <ProjectFiles entries={[]} codes={null} onFiles={vi.fn()} drive={drive} />;
    }
    render(<Project />);
    expect(screen.queryByRole("button", { name: UPLOAD_TEXT.drive.choose })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Choose folder" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Choose files" })).toBeInTheDocument();
  });
});
