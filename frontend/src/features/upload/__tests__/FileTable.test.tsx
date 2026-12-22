import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { flushSync } from "react-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { Provider } from "@/lib/api/types";
import { FileTable, filePageOf } from "../components/FileTable";
import { UploadBar } from "../components/UploadBar";
import { newEntry, type References, type UploadEntry } from "../uploadEntries";
import { CODE_SETS } from "./uploadFixtures";

const REFERENCES: References = {
  providers: [{ id: "prov-1", name: "Elena Varga", credential: "MD", place_code: "11", payer: null } as Provider],
  places: [{ code: "11", name: "Office" }],
  payers: [],
  codeSets: CODE_SETS,
};

function row(index: number, billed = "99213"): UploadEntry {
  const name = `visit-${String(index).padStart(3, "0")}.pdf`;
  const file = new File([`%PDF ${name}`], name, { type: "application/pdf" });
  return { ...newEntry(file, `file-${index}`), providerId: "prov-1", serviceDate: "2026-11-25", placeCode: "11", billed, pageOne: "read" };
}

const ACTIONS = { onUpdate: vi.fn(), onPlace: vi.fn(), onPayer: vi.fn(), onConfirm: vi.fn(), onSplit: vi.fn(), onRemove: vi.fn(), onConfirmAll: vi.fn() };

function Paged({ entries }: { entries: UploadEntry[] }) {
  const [page, setPage] = useState(0);
  const reveal = (entry: UploadEntry) => flushSync(() => setPage(filePageOf(entries.indexOf(entry))));
  return (
    <>
      <FileTable entries={entries} references={REFERENCES} reading={0} page={page} onPage={setPage} {...ACTIONS} />
      <UploadBar entries={entries} count={entries.length} canStart={false} error={null} onStart={vi.fn()} onReveal={reveal} />
    </>
  );
}

beforeEach(() => {
  Element.prototype.scrollIntoView = vi.fn();
});

describe("FileTable", () => {
  it("shows 50 files a page and moves between pages", async () => {
    render(<Paged entries={Array.from({ length: 120 }, (_, index) => row(index + 1))} />);
    const table = screen.getByRole("table", { name: "Files" });
    expect(table.querySelectorAll("tbody tr")).toHaveLength(50);
    expect(screen.getByText("1–50 of 120")).toBeInTheDocument();
    await userEvent.setup().click(screen.getByRole("button", { name: "Next" }));
    expect(screen.getByText("51–100 of 120")).toBeInTheDocument();
    expect(screen.getByText("visit-051.pdf")).toBeInTheDocument();
    expect(screen.queryByText("visit-050.pdf")).not.toBeInTheDocument();
  });

  it("Show opens the page that holds the first file to fix and focuses its codes", async () => {
    const entries = Array.from({ length: 70 }, (_, index) => row(index + 1, index === 61 ? "9921" : "99213"));
    render(<Paged entries={entries} />);
    expect(screen.queryByText("visit-062.pdf")).not.toBeInTheDocument();
    await userEvent.setup().click(screen.getByRole("button", { name: "Show" }));
    expect(screen.getByText("51–70 of 70")).toBeInTheDocument();
    expect(screen.getByRole("textbox", { name: "Billed codes for visit-062.pdf" })).toHaveFocus();
  });

  it("shows a file the server refused as left out with its reason, without fields to fill in", () => {
    const refused: UploadEntry = { ...row(2), pageOne: "refused", refusal: "Visit-002.pdf is larger than 40 MB" };
    render(<Paged entries={[row(1), refused]} />);
    const line = screen.getByText("visit-002.pdf").closest("tr");
    expect(line).toHaveTextContent("Visit-002.pdf is larger than 40 MB");
    expect(line).toHaveTextContent("Left out");
    expect(screen.queryByRole("textbox", { name: "Billed codes for visit-002.pdf" })).not.toBeInTheDocument();
    expect(screen.getByText("1 left out")).toBeInTheDocument();
  });

  it("shows a visit code read from the note in the file's codes until someone types over it", async () => {
    const fromNote: UploadEntry = { ...row(1), billed: null, noteCode: "99214" };
    const onUpdate = vi.fn();
    render(<FileTable entries={[fromNote, row(2)]} references={REFERENCES} reading={0} page={0} onPage={vi.fn()} {...ACTIONS} onUpdate={onUpdate} />);
    const codes = screen.getByRole("textbox", { name: "Billed codes for visit-001.pdf" });
    expect(codes).toHaveValue("99214");
    expect(codes.closest("td")).toHaveTextContent("Read from note");
    expect(codes.closest("tr")).toHaveTextContent("Ready");
    expect(screen.getByRole("textbox", { name: "Billed codes for visit-002.pdf" }).closest("td")).not.toHaveTextContent("Read from note");
    await userEvent.setup().type(codes, "5");
    expect(onUpdate).toHaveBeenLastCalledWith("file-1", { billed: "992145" });
  });

  it("shows no pager for one page of files", () => {
    render(<Paged entries={[row(1), row(2)]} />);
    expect(screen.queryByRole("navigation", { name: "Pages" })).not.toBeInTheDocument();
  });
});
