import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { fakePdf, page, run } from "@/components/shared/pdf-view/__tests__/fakePdf";
import { holdPage } from "@/components/shared/leave-guard/leaveGuard";
import { getSource, getSourceDocument, splitSource } from "@/lib/api/sources";
import type { SourceDetail } from "@/lib/api/types";
import { SplitView } from "../SplitView";
import { heldFile, SPLIT_FILE } from "./splitFixtures";

vi.mock("@/lib/api/sources", () => ({
  getSource: vi.fn(),
  getSourceDocument: vi.fn(),
  keepSourceWhole: vi.fn(),
  removeSource: vi.fn(),
  splitSource: vi.fn(),
}));

let turn = 0;

function show(source: SourceDetail, changing: boolean) {
  turn += 1;
  const id = `changed-${turn}`;
  vi.mocked(getSource).mockResolvedValue({ ...source, id });
  const pdf = fakePdf(Array.from({ length: source.pages }, (_, index) => page(run(`Page ${index + 1}`, 50, 700))));
  const [onReady, onClose, onEdited] = [vi.fn(), vi.fn(), vi.fn()];
  render(<SplitView sourceId={id} open={pdf.open} changing={changing} onEdited={onEdited} onReady={onReady} onClose={onClose} />);
  return { id, onReady, onClose, onEdited };
}

beforeEach(() => {
  vi.clearAllMocks();
  vi.mocked(getSourceDocument).mockImplementation(async () => new ArrayBuffer(8));
});

describe("changing the split of a file whose notes are ready", () => {
  it("opens the notes as they were split and hands them over only after the new split", async () => {
    const { id, onReady } = show(SPLIT_FILE, true);
    vi.mocked(splitSource).mockResolvedValue({ ...SPLIT_FILE, id, revision: 2 });
    fireEvent.click(await screen.findByRole("button", { name: "Start new note at page 3" }));
    expect(onReady).not.toHaveBeenCalled();

    fireEvent.click(screen.getByRole("button", { name: "Split into 3 notes" }));

    await waitFor(() => expect(splitSource).toHaveBeenCalledWith(id, [[2], [3], [4]], 1));
    await waitFor(() => expect(onReady).toHaveBeenCalledWith(expect.objectContaining({ id, revision: 2 })));
  });
});

describe("leaving a split that was changed", () => {
  it("asks before Back to files throws the changes away, and not when nothing changed", async () => {
    const { onClose, onEdited } = show(heldFile(), false);
    const ask = vi.spyOn(window, "confirm").mockReturnValue(false);
    const release = holdPage("Leave this page?");
    fireEvent.click(await screen.findByRole("button", { name: "Back to files" }));
    expect(ask).not.toHaveBeenCalled();
    expect(onClose).toHaveBeenCalledTimes(1);

    fireEvent.click(await screen.findByRole("button", { name: "Start new note at page 3" }));
    expect(onEdited).toHaveBeenLastCalledWith(true);
    fireEvent.click(screen.getByRole("button", { name: "Back to files" }));

    expect(ask).toHaveBeenCalledTimes(1);
    expect(onClose).toHaveBeenCalledTimes(1);
    release();
  });
});
