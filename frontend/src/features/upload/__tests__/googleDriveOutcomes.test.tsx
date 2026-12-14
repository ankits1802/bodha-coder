import { render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { DOCX, FOLDER, PDF, PICKER, bytes, installGoogle, listing, pickedDocs, removeGoogle } from "./googleDriveFakes";
import { DriveHarness as Harness, answerWith, fetchMock, pressDrive, requestedUrls } from "./googleDriveHarness";

const NOTE = "2026-10-02 - SYNTHETIC PATIENT - 99309.pdf";
const DOWNLOAD_PDF = "https://www.googleapis.com/drive/v3/files/pdf-1?alt=media&supportsAllDrives=true";
const DOWNLOAD_DOCX = "https://www.googleapis.com/drive/v3/files/docx-1?alt=media&supportsAllDrives=true";
const ADAM_FOLDER = { id: "folder-1", name: "Adam charts", mimeType: FOLDER };

beforeEach(() => {
  fetchMock.mockReset();
  vi.stubGlobal("fetch", fetchMock);
});

afterEach(() => {
  vi.unstubAllGlobals();
  removeGoogle();
});

describe("what a Google Drive pick brings back", () => {
  it("lists a picked folder's notes like a chosen folder and names what it skips and why", async () => {
    installGoogle({ picked: pickedDocs(ADAM_FOLDER) });
    answerWith({
      "/drive/v3/files": () =>
        listing([
          { id: "pdf-1", name: NOTE, mimeType: PDF },
          { id: "doc-1", name: "Care plan", mimeType: "application/vnd.google-apps.document" },
          { id: "xlsx-1", name: "Facility census Oct.xlsx", mimeType: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" },
          { id: "folder-2", name: "October", mimeType: FOLDER },
        ]),
      [DOWNLOAD_PDF]: () => bytes("%PDF"),
    });
    const onFiles = vi.fn();
    render(<Harness picker={PICKER} onFiles={onFiles} />);

    await pressDrive();

    await waitFor(() => expect(onFiles).toHaveBeenCalledTimes(1));
    expect((onFiles.mock.calls[0]?.[0] ?? []).map((file: File) => file.webkitRelativePath)).toEqual([`Google Drive · Adam charts/${NOTE}`]);
    const listed = new URL(requestedUrls()[0] ?? "");
    expect(Object.fromEntries(listed.searchParams)).toEqual({
      q: "'folder-1' in parents and trashed = false",
      fields: "nextPageToken,files(id,name,mimeType)",
      pageSize: "1000",
      supportsAllDrives: "true",
      includeItemsFromAllDrives: "true",
    });
    expect(requestedUrls()).toHaveLength(2);
    expect(screen.getByText("Care plan · Google Docs file, not PDF or Word")).toBeInTheDocument();
    expect(screen.getByText("Facility census Oct.xlsx · Not PDF or Word")).toBeInTheDocument();
    expect(screen.getByText("October · Folder inside the folder")).toBeInTheDocument();
  });

  it("asks for the folder's files when Google lists none of them", async () => {
    installGoogle({ picked: pickedDocs(ADAM_FOLDER) });
    answerWith({ "/drive/v3/files": () => listing([]) });
    const onFiles = vi.fn();
    render(<Harness picker={PICKER} onFiles={onFiles} />);

    await pressDrive();

    expect(await screen.findByText("Open the folder and select its files: Adam charts")).toBeInTheDocument();
    expect(onFiles).not.toHaveBeenCalled();
  });

  it("names each file Google Drive would not give and hands on the rest", async () => {
    installGoogle({ picked: pickedDocs({ id: "pdf-1", name: NOTE, mimeType: PDF }, { id: "docx-1", name: "locked.docx", mimeType: DOCX }) });
    answerWith({ [DOWNLOAD_PDF]: () => bytes("%PDF"), [DOWNLOAD_DOCX]: () => new Response("", { status: 403 }) });
    const onFiles = vi.fn();
    render(<Harness picker={PICKER} onFiles={onFiles} />);

    await pressDrive();

    expect(await screen.findByText("locked.docx · Google Drive refused access")).toBeInTheDocument();
    expect((onFiles.mock.calls[0]?.[0] ?? []).map((file: File) => file.name)).toEqual([NOTE]);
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
    release();
    await waitFor(() => expect(screen.queryByText(/Fetching/)).not.toBeInTheDocument());
  });

  it.each([
    ["cancelling the Picker", { picked: { action: "cancel" } }],
    ["closing the Google window", { picked: pickedDocs(), token: { error: "popup_closed" } }],
    ["refusing Drive access", { picked: pickedDocs(), token: { response: { error: "access_denied" } } }],
  ])("changes nothing after %s", async (_case, options) => {
    installGoogle(options);
    const onFiles = vi.fn();
    render(<Harness picker={PICKER} onFiles={onFiles} />);

    await pressDrive();

    await waitFor(() => expect(screen.getByRole("button", { name: "Google Drive" })).not.toHaveAttribute("aria-busy"));
    expect(onFiles).not.toHaveBeenCalled();
    expect(fetchMock).not.toHaveBeenCalled();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    expect(screen.queryByRole("status")).not.toBeInTheDocument();
  });

  it("says so when the Google window cannot open", async () => {
    installGoogle({ picked: pickedDocs(), token: { error: "popup_failed_to_open" } });
    render(<Harness picker={PICKER} onFiles={vi.fn()} />);

    await pressDrive();

    expect(await screen.findByRole("alert")).toHaveTextContent("The Google window could not open. Allow pop-ups for this site and try again.");
  });
});

