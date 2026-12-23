import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { handOffFiles } from "@/components/shared/upload-drop/droppedFiles";
import { forgetRemote } from "@/hooks/remoteCache";
import { ApiError } from "@/lib/api/errors";
import { getSource, getSources, holdFile, placeParts, previewParts } from "@/lib/api/sources";
import type { FilePreview, Provider, SourceDetail, UploadResult } from "@/lib/api/types";
import { previewFiles } from "@/lib/api/uploads";
import { CODE_SETS, filePreview, held } from "../../__tests__/uploadFixtures";
import { UploadWorkspace } from "../../components/UploadWorkspace";
import type { References } from "../../uploadEntries";
import { heldFile, SPLIT_FILE } from "./splitFixtures";

vi.mock("@/lib/api/sources", async (original) => ({
  ...(await original<typeof import("@/lib/api/sources")>()),
  getSource: vi.fn(),
  getSources: vi.fn(),
  holdFile: vi.fn(),
  placeParts: vi.fn(),
  previewParts: vi.fn(),
}));
vi.mock("@/lib/api/uploads", async (original) => ({ ...(await original<typeof import("@/lib/api/uploads")>()), previewFiles: vi.fn() }));

const REFERENCES: References = {
  providers: [{ id: "prov-1", name: "Elena Varga", credential: "MD", place_code: "11", payer: null, active: true } as Provider],
  places: [{ code: "11", name: "Office" }],
  payers: [],
  codeSets: CODE_SETS,
};
const PLACED: UploadResult = { batch_id: "batch-1", batch_ids: ["batch-1"], run_id: "run-1", accepted: ["note.pdf"], duplicates: [], same_visits: [], outside_codes: [] };

function readable(change: Partial<FilePreview> = {}): FilePreview {
  return filePreview({ cpt: "99213", provider_id: "prov-1", service_date: "2026-11-20", place_code: "11", place_read: true, ...change });
}

async function openQueue(sources: SourceDetail[]): Promise<HTMLElement> {
  vi.mocked(getSources).mockResolvedValue(sources);
  render(<UploadWorkspace references={REFERENCES} maxFileMb={40} onUploaded={vi.fn()} />);
  return screen.findByRole("region", { name: "Files to Split" });
}

async function addNotesAndRemoveSecond(): Promise<void> {
  const user = userEvent.setup();
  await openQueue([SPLIT_FILE]);
  await user.click(screen.getByRole("button", { name: "Add the notes of clinic.pdf" }));
  await user.click(await screen.findByRole("button", { name: "Remove Note 2 of 2, page 4.pdf" }));
  const start = await screen.findByRole("button", { name: "Start reading 1 note" });
  await waitFor(() => expect(start).toBeEnabled());
  await user.click(start);
}

beforeEach(() => {
  forgetRemote("sources:");
  forgetRemote("source:source-1");
  vi.mocked(getSource).mockReset().mockResolvedValue(SPLIT_FILE);
  vi.mocked(getSources).mockReset();
  vi.mocked(holdFile).mockReset();
  vi.mocked(placeParts).mockReset().mockResolvedValue(PLACED);
  vi.mocked(previewParts)
    .mockReset()
    .mockImplementation(async (_, ids) => ids.map(() => readable()));
  vi.mocked(previewFiles).mockReset().mockResolvedValue([readable({ needs_split: true })]);
});

describe("notes of a split file in the upload", () => {
  it("records a note the person removed, and lists the files to split again once the rest is sent", async () => {
    await addNotesAndRemoveSecond();

    expect(await screen.findByRole("heading", { name: "Upload Complete" })).toBeInTheDocument();
    expect(placeParts).toHaveBeenCalledWith("source-1", {
      parts: [{ part_id: "part-2", upload_anyway: false, leave_out: "removed" }],
      visit_type: expect.any(String),
    });
    vi.mocked(getSources).mockResolvedValue([]);
    await userEvent.setup().click(screen.getByRole("button", { name: "Upload more" }));

    await waitFor(() => expect(screen.queryByRole("region", { name: "Files to Split" })).not.toBeInTheDocument());
  });

  it("completes with a warning when only recording the notes left out fails", async () => {
    vi.mocked(placeParts).mockResolvedValueOnce(PLACED).mockRejectedValueOnce(new ApiError(409, "conflict", "not saved"));

    await addNotesAndRemoveSecond();

    expect(await screen.findByRole("heading", { name: "Upload Complete" })).toBeInTheDocument();
    expect(screen.getByText("Some notes left out could not be recorded, so their file stays in Files to Split.")).toBeInTheDocument();
  });

  it("offers a file back when all its notes were removed", async () => {
    const user = userEvent.setup();
    await openQueue([SPLIT_FILE]);
    await user.click(screen.getByRole("button", { name: "Add the notes of clinic.pdf" }));
    await user.click(await screen.findByRole("button", { name: "Remove Note 1 of 2, pages 2-3.pdf" }));
    await user.click(screen.getByRole("button", { name: "Remove Note 2 of 2, page 4.pdf" }));

    expect(await screen.findByRole("button", { name: "Add the notes of clinic.pdf" })).toBeInTheDocument();
    expect(placeParts).not.toHaveBeenCalled();
  });
});

describe("the list of files to split", () => {
  it("offers Change split only for a file whose notes are ready", async () => {
    const queue = await openQueue([SPLIT_FILE, heldFile({ id: "source-2", file_name: "other.pdf" })]);

    expect(within(queue).getByRole("button", { name: "Change the split of clinic.pdf" })).toBeInTheDocument();
    expect(within(queue).queryByRole("button", { name: "Change the split of other.pdf" })).not.toBeInTheDocument();
  });

  it("says the list could not be loaded and loads it on Try again", async () => {
    vi.mocked(getSources).mockRejectedValueOnce(new ApiError(500, "error", "down")).mockResolvedValue([SPLIT_FILE]);
    render(<UploadWorkspace references={REFERENCES} maxFileMb={40} onUploaded={vi.fn()} />);

    expect(await screen.findByRole("alert")).toHaveTextContent("The files to split could not be loaded");
    await userEvent.setup().click(screen.getByRole("button", { name: "Try again" }));

    expect(await screen.findByRole("region", { name: "Files to Split" })).toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("holds a file once when Split is pressed again while it is being sent", async () => {
    const sending = held();
    vi.mocked(getSources).mockResolvedValue([]);
    vi.mocked(holdFile).mockImplementation(async () => {
      await sending.wait;
      return heldFile({ state: "reading" });
    });
    vi.mocked(getSource).mockResolvedValue(heldFile({ state: "reading" }));
    render(<UploadWorkspace references={REFERENCES} maxFileMb={40} onUploaded={vi.fn()} />);
    act(() => handOffFiles([new File(["%PDF"], "day.pdf", { type: "application/pdf" })]));
    const split = await screen.findByRole("button", { name: "Split day.pdf" });

    await userEvent.setup().click(split);

    expect(split).toBeDisabled();
    await act(async () => {
      sending.release();
    });
    expect(await screen.findByText("Finding the notes in this file")).toBeInTheDocument();
    expect(holdFile).toHaveBeenCalledTimes(1);
  });
});
