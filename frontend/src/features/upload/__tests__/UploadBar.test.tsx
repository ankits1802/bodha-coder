import { act, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { Provider } from "@/lib/api/types";
import { FileSummary } from "../components/FileSummary";
import { FileTable } from "../components/FileTable";
import { UploadBar } from "../components/UploadBar";
import { newEntry, type References, type UploadEntry } from "../uploadEntries";
import { CODE_SETS } from "./uploadFixtures";

const REFERENCES: References = {
  providers: [{ id: "prov-1", name: "Elena Varga", credential: "MD", place_code: "11", payer: null } as Provider],
  places: [
    { code: "11", name: "Office" },
    { code: "31", name: "Skilled nursing facility" },
  ],
  payers: [],
  codeSets: CODE_SETS,
};

function row(name: string, change: Partial<UploadEntry>): UploadEntry {
  const file = new File([`%PDF ${name}`], name, { type: "application/pdf" });
  return { ...newEntry(file, name), providerId: "prov-1", serviceDate: "2026-11-25", placeCode: "11", billed: "99213", pageOne: "read", ...change };
}

const READY = row("a.pdf", {});
const GUESSED = row("b.pdf", { placeCode: "31", guessed: ["placeCode"], toCheck: ["placeCode"] });
const BAD_CODE = row("c.pdf", { billed: "9921" });

function renderScreen(entries: UploadEntry[]) {
  const actions = { onUpdate: vi.fn(), onPlace: vi.fn(), onPayer: vi.fn(), onConfirm: vi.fn(), onSplit: vi.fn(), onRemove: vi.fn(), onConfirmAll: vi.fn() };
  render(
    <>
      <FileTable entries={entries} references={REFERENCES} reading={0} page={0} onPage={vi.fn()} {...actions} />
      <UploadBar entries={entries} count={entries.length} canStart={false} error={null} onStart={vi.fn()} />
    </>,
  );
}

beforeEach(() => {
  Element.prototype.scrollIntoView = vi.fn();
});

afterEach(() => {
  vi.useRealTimers();
});

describe("UploadBar", () => {
  it("counts rows to check apart from the ready ones and Show focuses the guessed field", async () => {
    renderScreen([READY, GUESSED, BAD_CODE]);
    expect(screen.getByText("1 note ready")).toBeInTheDocument();
    expect(screen.getByText("1 file to check")).toBeInTheDocument();
    expect(screen.getByText("1 file has a code to fix")).toBeInTheDocument();
    await userEvent.setup().click(screen.getByRole("button", { name: "Show" }));
    expect(screen.getByRole("combobox", { name: "Place of service for b.pdf" })).toHaveFocus();
  });

  it("Show focuses the billed codes of a row with a code to fix", async () => {
    renderScreen([READY, BAD_CODE]);
    await userEvent.setup().click(screen.getByRole("button", { name: "Show" }));
    expect(screen.getByRole("textbox", { name: "Billed codes for c.pdf" })).toHaveFocus();
  });

  it("takes the focus to the reason sending stopped when the table comes back", () => {
    render(<UploadBar entries={[READY]} count={1} canStart error="Scan.pdf is larger than 40 MB" onStart={vi.fn()} />);
    expect(screen.getByRole("alert")).toHaveTextContent("Scan.pdf is larger than 40 MB");
    expect(screen.getByRole("alert")).toHaveFocus();
  });

  it("Show focuses the missing date of a row without one", async () => {
    renderScreen([row("d.pdf", { serviceDate: "" })]);
    expect(screen.getByText("1 file needs a provider, date and place")).toBeInTheDocument();
    await userEvent.setup().click(screen.getByRole("button", { name: "Show" }));
    expect(screen.getByRole("textbox", { name: "Date of service for d.pdf" })).toHaveFocus();
  });
});

describe("FileSummary", () => {
  it("announces the counts once they settle, and keeps Confirm all out of the announcement", () => {
    vi.useFakeTimers();
    const entries = [READY, GUESSED, row("e.pdf", { toCheck: ["providerId"], guessed: ["providerId"] })];
    const { container, rerender } = render(<FileSummary entries={entries} reading={3} onConfirmAll={vi.fn()} />);
    expect(screen.getByText("Reading 3 files")).toBeInTheDocument();
    rerender(<FileSummary entries={entries} reading={0} onConfirmAll={vi.fn()} />);
    const live = container.querySelector("[aria-live]");
    expect(live).toBeEmptyDOMElement();
    act(() => {
      vi.advanceTimersByTime(1000);
    });
    expect(live).toHaveTextContent("3 files: 1 ready, 2 to check, 0 to fix");
    expect(screen.getByRole("button", { name: "Confirm all 2" }).closest("[aria-live]")).toBeNull();
  });
});
