import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { fakePdf, page, run } from "@/components/shared/pdf-view/__tests__/fakePdf";
import { ApiError } from "@/lib/api/errors";
import { getSource, getSourceDocument, keepSourceWhole, removeSource, splitSource } from "@/lib/api/sources";
import type { SourceDetail } from "@/lib/api/types";
import { SplitView } from "../SplitView";
import { heldFile, SPLIT_FILE } from "./splitFixtures";

vi.mock("@/lib/api/sources", () => ({
  getSource: vi.fn(),
  getSourceDocument: vi.fn(async () => new ArrayBuffer(8)),
  keepSourceWhole: vi.fn(),
  removeSource: vi.fn(async () => undefined),
  splitSource: vi.fn(),
}));

let turn = 0;

function show(source: SourceDetail) {
  turn += 1;
  const id = `source-${turn}`;
  vi.mocked(getSource).mockResolvedValue({ ...source, id });
  const pdf = fakePdf(Array.from({ length: source.pages }, (_, index) => page(run(`Page ${index + 1}`, 50, 700))));
  const [onReady, onClose] = [vi.fn(), vi.fn()];
  render(<SplitView sourceId={id} open={pdf.open} onReady={onReady} onClose={onClose} />);
  return { id, onReady, onClose };
}

async function section(name: string): Promise<HTMLElement> {
  return screen.findByRole("region", { name });
}

function choose(menu: string, item: string): void {
  fireEvent.click(screen.getByRole("button", { name: menu }));
  fireEvent.click(screen.getByRole("menuitem", { name: item }));
}

beforeEach(() => {
  vi.clearAllMocks();
});

describe("SplitView", () => {
  it("shows each note found with its patient, provider, date and pages, and the pages in no note", async () => {
    show(heldFile());

    const first = await section("Note 1");
    expect(within(first).getByText("Ana Cole · Elena Varga · 20 Nov 2026")).toBeInTheDocument();
    expect(within(first).getAllByRole("button", { name: /^Open page/ })).toHaveLength(2);
    expect(within(await section("Note 2")).getByText("Same visit as another note")).toBeInTheDocument();
    expect(within(await section("Left Out")).getByRole("button", { name: "Open page 1" })).toBeInTheDocument();
    expect(vi.mocked(getSourceDocument)).toHaveBeenCalledTimes(1);
  });

  it("splits by the pages the person set, with every step a button and each change announced", async () => {
    const { id } = show(heldFile());
    vi.mocked(splitSource).mockResolvedValue({ ...SPLIT_FILE, id, state: "splitting" });
    await section("Note 1");

    const cut = screen.getByRole("button", { name: "Start new note at page 3" });
    cut.focus();
    fireEvent.click(cut);
    expect(screen.getByText("Note 2 starts on page 3")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Open page 3" })).toHaveFocus();
    choose("Actions for page 1", "Move to note 1");
    choose("Actions for note 3", "Join with note 2");
    fireEvent.click(screen.getByRole("button", { name: "Split into 2 notes" }));

    await waitFor(() => expect(splitSource).toHaveBeenCalledWith(id, [[1, 2], [3, 4]], 0));
    expect(await screen.findByText("Splitting the file")).toBeInTheDocument();
  });

  it("says why a split was refused and keeps the pages as they were set", async () => {
    show(heldFile());
    vi.mocked(splitSource).mockRejectedValue(new ApiError(409, "conflict", "someone else changed this split; open it again"));
    await section("Note 1");

    fireEvent.click(screen.getByRole("button", { name: "Split into 2 notes" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("Someone else changed this split; open it again");
    expect(await section("Note 2")).toBeInTheDocument();
  });

  it("removes the file only once the person confirms it", async () => {
    const { id, onClose } = show(heldFile());
    await section("Note 1");

    choose("File actions", "Remove file");
    const dialog = await screen.findByRole("dialog", { name: "Remove File" });
    expect(dialog).toHaveTextContent("clinic.pdf will not be split or uploaded.");
    expect(removeSource).not.toHaveBeenCalled();
    fireEvent.click(within(dialog).getByRole("button", { name: "Remove file" }));

    await waitFor(() => expect(onClose).toHaveBeenCalledTimes(1));
    expect(removeSource).toHaveBeenCalledWith(id);
  });

  it("keeps the file as one note from the menu", async () => {
    const { id } = show(heldFile());
    vi.mocked(keepSourceWhole).mockResolvedValue({ ...heldFile(), id, state: "splitting" });
    await section("Note 1");

    choose("File actions", "Keep as one note");
    await waitFor(() => expect(keepSourceWhole).toHaveBeenCalledWith(id, 0));
  });

  it("hands over the notes once their files are made", async () => {
    const { id, onReady } = show(SPLIT_FILE);
    await waitFor(() => expect(onReady).toHaveBeenCalledWith(expect.objectContaining({ id, state: "placing" })));
  });

  it("starts from the whole file when its notes could not be found", async () => {
    show(heldFile({ state: "failed", proposed: [], left_out: [] }));
    expect(await screen.findByText("Bodha could not find the notes in this file")).toBeInTheDocument();
    expect(within(await section("Note 1")).getAllByRole("button", { name: /^Open page/ })).toHaveLength(4);
  });
});
