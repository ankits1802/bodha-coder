import { render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ProjectFiles } from "../components/ProjectFiles";
import { useGoogleDrive } from "../useGoogleDrive";
import { DOCX, FOLDER, PDF, PICKER, TOKEN, bytes, installGoogle, pickedDocs, removeGoogle } from "./googleDriveFakes";
import { DriveHarness as Harness, answerWith, fetchMock, pressDrive, requestedUrls } from "./googleDriveHarness";

const NOTE = "2026-10-02 - SYNTHETIC PATIENT - 99309.pdf";
const WORD_NOTE = "2026-10-06 - SYNTHETIC PATIENT - 99309";
const DOWNLOAD_PDF = "https://www.googleapis.com/drive/v3/files/pdf-1?alt=media&supportsAllDrives=true";
const DOWNLOAD_DOCX = "https://www.googleapis.com/drive/v3/files/docx-1?alt=media&supportsAllDrives=true";

beforeEach(() => {
  fetchMock.mockReset();
  vi.stubGlobal("fetch", fetchMock);
});

afterEach(() => {
  vi.unstubAllGlobals();
  removeGoogle();
});

describe("Google Drive on the upload screen", () => {
  it("asks Google for a drive.file token, opens the Picker on notes, fetches each pick and hands the files on", async () => {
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
    expect(google.tokenConfigs.map((config) => [config.client_id, config.scope, config.include_granted_scopes])).toEqual([
      [PICKER.client_id, "https://www.googleapis.com/auth/drive.file", false],
    ]);
    const builder = google.builders[0];
    if (!builder) throw new Error("the Picker was never built");
    expect(builder.calls).toEqual({ appId: "123456789012", developerKey: "synthetic-picker-key", token: TOKEN, origin: window.location.origin });
    expect(builder.features).toEqual(["multiselectEnabled"]);
    const kinds = `${PDF},${DOCX},${FOLDER}`;
    expect(builder.views.map((view) => view.calls)).toEqual([
      { viewId: "all", includeFolders: true, selectFolder: true, mimeTypes: kinds, mode: "list" },
      { viewId: "all", includeFolders: true, selectFolder: true, mimeTypes: kinds, mode: "list", enableDrives: true },
    ]);
    expect(requestedUrls().sort()).toEqual([DOWNLOAD_DOCX, DOWNLOAD_PDF]);
    for (const [, init] of fetchMock.mock.calls) {
      expect(init?.headers).toEqual({ Authorization: `Bearer ${TOKEN}` });
      expect(init?.credentials).toBe("omit");
    }
  });

  it("loads Google's two scripts only when the button is used", async () => {
    answerWith({ [DOWNLOAD_PDF]: () => bytes("%PDF") });
    const onFiles = vi.fn();
    render(<Harness picker={PICKER} onFiles={onFiles} />);
    expect(document.head.querySelectorAll("script")).toHaveLength(0);

    await pressDrive();

    const scripts = [...document.head.querySelectorAll("script")];
    expect(scripts.map((script) => script.src)).toEqual(["https://apis.google.com/js/api.js", "https://accounts.google.com/gsi/client"]);
    const google = installGoogle({ picked: pickedDocs({ id: "pdf-1", name: NOTE, mimeType: PDF }) });
    scripts.forEach((script) => script.dispatchEvent(new Event("load")));
    await waitFor(() => expect(onFiles).toHaveBeenCalledTimes(1));
    expect(google.pickerLoads).toBe(1);
  });
});

describe("Google Drive without its settings", () => {
  it("offers no Google Drive button on the upload screen or in a project's notes", () => {
    render(<Harness picker={null} onFiles={vi.fn()} />);
    expect(screen.queryByRole("button", { name: "Google Drive" })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Choose files" })).toBeInTheDocument();
  });

  it("keeps a project's folder and file pickers when the Picker is off", () => {
    function Project() {
      const drive = useGoogleDrive(null, vi.fn());
      return <ProjectFiles entries={[]} codes={null} onFiles={vi.fn()} drive={drive} />;
    }
    render(<Project />);
    expect(screen.queryByRole("button", { name: "Google Drive" })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Choose folder" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Choose files" })).toBeInTheDocument();
  });
});
