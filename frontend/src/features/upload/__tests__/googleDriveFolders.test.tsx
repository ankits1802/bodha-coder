import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { reportError } from "@/lib/errorReports/client";
import { folderOf } from "../projectFolders";
import { UPLOAD_TEXT } from "../strings";
import { FOLDER, GOOGLE_DOC, PDF, PICKER, bytes, driveError, installGoogle, json, pickedDocs, removeGoogle } from "./googleDriveFakes";
import { DriveHarness as Harness, answerWith, fetchMock, pressDrive, requestedUrls } from "./googleDriveHarness";
import { serveDrive } from "./googleDriveServer";

vi.mock("@/lib/errorReports/client", () => ({ reportError: vi.fn() }));
vi.mock("@/lib/api/drive");

const words = UPLOAD_TEXT.drive;
const FILES = "https://www.googleapis.com/drive/v3/files";
const EXPORT_DOC = `${FILES}/doc-1/export?mimeType=application%2Fvnd.openxmlformats-officedocument.wordprocessingml.document`;
const VISITS = { id: "folder-1", name: "Visits", mimeType: FOLDER };

function listing(folderId: string, pageToken: string | null = null): string {
  const params = new URLSearchParams({
    q: `'${folderId}' in parents and trashed = false`,
    fields: "nextPageToken,files(id,name,mimeType,size)",
    pageSize: "1000",
    supportsAllDrives: "true",
    includeItemsFromAllDrives: "true",
    corpora: "allDrives",
  });
  if (pageToken) params.set("pageToken", pageToken);
  return `${FILES}?${params.toString()}`;
}

function download(id: string): string {
  return `${FILES}/${id}?alt=media&supportsAllDrives=true`;
}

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

describe("a folder picked in Google Drive", () => {
  it("is listed page by page with every folder inside it, and its notes arrive in folders named like Drive's", async () => {
    installGoogle({ picked: pickedDocs(VISITS) });
    answerWith({
      [listing("folder-1")]: () =>
        json({ nextPageToken: "page-2", files: [{ id: "pdf-1", name: "a.pdf", mimeType: PDF, size: "1200" }, { id: "folder-2", name: "Week 1", mimeType: FOLDER }] }),
      [listing("folder-1", "page-2")]: () =>
        json({ files: [{ id: "sheet-1", name: "Census", mimeType: "application/vnd.google-apps.spreadsheet" }, { id: "folder-4", name: "Week 2", mimeType: FOLDER }] }),
      [listing("folder-2")]: () => json({ files: [{ id: "doc-1", name: "b", mimeType: GOOGLE_DOC }] }),
      [listing("folder-4")]: () => json({ files: [] }),
      [download("pdf-1")]: () => bytes("%PDF"),
      [EXPORT_DOC]: () => bytes("PK"),
    });
    const onFiles = vi.fn();
    render(<Harness picker={PICKER} onFiles={onFiles} />);

    await pressDrive();

    await waitFor(() => expect(onFiles).toHaveBeenCalledTimes(1));
    expect(handedOn(onFiles).map((file) => [file.name, file.webkitRelativePath, folderOf(file)])).toEqual([
      ["a.pdf", "Visits/a.pdf", "Visits"],
      ["b.docx", "Visits/Week 1/b.docx", "Week 1"],
    ]);
    expect(requestedUrls().slice(0, 4)).toEqual([listing("folder-1"), listing("folder-1", "page-2"), listing("folder-2"), listing("folder-4")]);
    expect(screen.getByText("Census · Not PDF, Word or Google Docs")).toBeInTheDocument();
    expect(screen.getByText("Visits · 3 files")).toBeInTheDocument();
    expect(screen.getByText(`Week 2 · ${words.folderRefused}`)).toBeInTheDocument();
    expect(screen.getAllByRole("button", { name: words.openFolder })).toHaveLength(2);
  });

  it("counts the files listed while the listing goes on", async () => {
    installGoogle({ picked: pickedDocs(VISITS) });
    let release: () => void = () => undefined;
    const held = new Promise<Response>((resolve) => (release = () => resolve(json({ files: [] }))));
    answerWith({
      [listing("folder-1")]: () => json({ nextPageToken: "page-2", files: [{ id: "pdf-1", name: "a.pdf", mimeType: PDF }, { id: "pdf-2", name: "b.pdf", mimeType: PDF }] }),
      [listing("folder-1", "page-2")]: () => held,
      [download("pdf-1")]: () => bytes("%PDF"),
      [download("pdf-2")]: () => bytes("%PDF"),
    });
    render(<Harness picker={PICKER} onFiles={vi.fn()} />);

    await pressDrive();

    expect(await screen.findByText("Listing 2 files…")).toBeInTheDocument();
    release();
    expect(await screen.findByText("Visits · 2 files")).toBeInTheDocument();
  });

  it("names a folder Google Drive refused or listed as empty, and opens the Picker inside it to select its files", async () => {
    const google = installGoogle({ picked: null });
    answerWith({
      [listing("folder-1")]: () => driveError(403, "insufficientFilePermissions"),
      [listing("folder-3")]: () => json({ files: [] }),
      [download("pdf-9")]: () => bytes("%PDF"),
    });
    const onFiles = vi.fn();
    render(<Harness picker={PICKER} onFiles={onFiles} />);

    await pressDrive();
    await waitFor(() => expect(google.builders[0]?.shown).toBe(true));
    google.builders[0]?.answer(pickedDocs(VISITS, { id: "folder-3", name: "Empty", mimeType: FOLDER }));

    expect(await screen.findByText(`Visits · ${words.folderRefused}`)).toBeInTheDocument();
    expect(screen.getByText(`Empty · ${words.folderRefused}`)).toBeInTheDocument();
    expect(onFiles).not.toHaveBeenCalled();
    await userEvent.setup().click(screen.getAllByRole("button", { name: words.openFolder })[0] as HTMLElement);

    await waitFor(() => expect(google.builders[1]?.shown).toBe(true));
    expect(google.builders[1]?.views.map((view) => view.calls)).toEqual([
      { viewId: "all", mode: "list", label: "Visits", parent: "folder-1", includeFolders: true, selectFolder: true },
    ]);
    google.builders[1]?.answer(pickedDocs({ id: "pdf-9", name: "c.pdf", mimeType: PDF }));
    await waitFor(() => expect(onFiles).toHaveBeenCalledTimes(1));
    expect(handedOn(onFiles).map((file) => file.webkitRelativePath)).toEqual(["Visits/c.pdf"]);
    expect(reportError).not.toHaveBeenCalled();
  });

  it("names a Google Docs file over Google's 10 MB export limit without reporting it", async () => {
    installGoogle({ picked: pickedDocs({ id: "doc-1", name: "SYNTHETIC long visit", mimeType: GOOGLE_DOC }) });
    answerWith({ [EXPORT_DOC]: () => driveError(403, "exportSizeLimitExceeded") });
    render(<Harness picker={PICKER} onFiles={vi.fn()} />);

    await pressDrive();

    expect(await screen.findByText(`SYNTHETIC long visit · ${words.fail.exportTooLarge}`)).toBeInTheDocument();
    expect(reportError).not.toHaveBeenCalled();
  });
});
