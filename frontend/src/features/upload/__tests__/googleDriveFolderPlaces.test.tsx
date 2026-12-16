import { render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { reportError } from "@/lib/errorReports/client";
import { UPLOAD_TEXT } from "../strings";
import { FOLDER, PDF, PICKER, bytes, driveError, installGoogle, json, pickedDocs, removeGoogle } from "./googleDriveFakes";
import { DriveHarness as Harness, answerWith, fetchMock, pressDrive, requestedUrls } from "./googleDriveHarness";
import { MY_DRIVE, download, listing, place } from "./googleDriveListing";
import { serveDrive } from "./googleDriveServer";

vi.mock("@/lib/errorReports/client", () => ({ reportError: vi.fn() }));
vi.mock("@/lib/api/drive");

const words = UPLOAD_TEXT.drive;
const VISITS = { id: "folder-1", name: "Visits", mimeType: FOLDER };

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

describe("where a picked Google Drive folder is listed", () => {
  it("is listed inside its own shared drive, and so is every folder in it", async () => {
    installGoogle({ picked: pickedDocs(VISITS) });
    answerWith({
      [place("folder-1")]: () => json({ driveId: "shared-7" }),
      [listing("folder-1", null, "shared-7")]: () => json({ files: [{ id: "pdf-1", name: "a.pdf", mimeType: PDF }, { id: "folder-2", name: "Week 1", mimeType: FOLDER }] }),
      [listing("folder-2", null, "shared-7")]: () => json({ files: [{ id: "pdf-2", name: "b.pdf", mimeType: PDF }] }),
      [download("pdf-1")]: () => bytes("%PDF"),
      [download("pdf-2")]: () => bytes("%PDF"),
    });
    const onFiles = vi.fn();
    render(<Harness picker={PICKER} onFiles={onFiles} />);

    await pressDrive();

    await waitFor(() => expect(onFiles).toHaveBeenCalledTimes(1));
    expect((onFiles.mock.calls[0]?.[0] as File[]).map((file) => file.webkitRelativePath)).toEqual(["Visits/a.pdf", "Visits/Week 1/b.pdf"]);
    expect(requestedUrls().slice(0, 3)).toEqual([place("folder-1"), listing("folder-1", null, "shared-7"), listing("folder-2", null, "shared-7")]);
  });

  it("names a folder whose listing Google says is incomplete, and takes none of its files", async () => {
    installGoogle({ picked: pickedDocs(VISITS) });
    answerWith({
      [place("folder-1")]: MY_DRIVE,
      [listing("folder-1")]: () => json({ incompleteSearch: true, files: [{ id: "pdf-1", name: "a.pdf", mimeType: PDF }] }),
    });
    const onFiles = vi.fn();
    render(<Harness picker={PICKER} onFiles={onFiles} />);

    await pressDrive();

    expect(await screen.findByText(`Visits · ${words.folderRefused}`)).toBeInTheDocument();
    expect(onFiles).not.toHaveBeenCalled();
    expect(requestedUrls()).toEqual([place("folder-1"), listing("folder-1")]);
    expect(reportError).not.toHaveBeenCalled();
  });

  it("names a folder Google will not say the place of, and lists nothing of it", async () => {
    installGoogle({ picked: pickedDocs(VISITS) });
    answerWith({ [place("folder-1")]: () => driveError(404, "notFound") });
    render(<Harness picker={PICKER} onFiles={vi.fn()} />);

    await pressDrive();

    expect(await screen.findByText(`Visits · ${words.folderRefused}`)).toBeInTheDocument();
    expect(requestedUrls()).toEqual([place("folder-1")]);
  });

});
