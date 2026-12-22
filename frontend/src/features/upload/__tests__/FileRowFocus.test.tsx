import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it, vi } from "vitest";
import type { Provider } from "@/lib/api/types";
import { FileTable } from "../components/FileTable";
import { newEntry, type EntryEdit, type References, type UploadEntry } from "../uploadEntries";
import { confirmed } from "../uploadEdits";
import { CODE_SETS } from "./uploadFixtures";

const REFERENCES: References = {
  providers: [{ id: "prov-1", name: "Elena Varga", credential: "MD", place_code: "11", payer: null } as Provider],
  places: [{ code: "11", name: "Office" }],
  payers: [],
  codeSets: CODE_SETS,
};

function row(index: number, change: Partial<UploadEntry> = {}): UploadEntry {
  const name = `visit-${index}.pdf`;
  const file = new File([`%PDF ${name}`], name, { type: "application/pdf" });
  return { ...newEntry(file, `file-${index}`), providerId: "prov-1", serviceDate: "2026-11-25", placeCode: "11", billed: "99213", pageOne: "read", ...change };
}

function Acting({ initial, listed = () => true }: { initial: UploadEntry[]; listed?: (entry: UploadEntry) => boolean }) {
  const [entries, setEntries] = useState(initial);
  const edit = (id: string, apply: (entry: UploadEntry) => UploadEntry) => setEntries((all) => all.map((entry) => (entry.id === id ? apply(entry) : entry)));
  const shown = entries.filter(listed);
  if (shown.length === 0) return null;
  return (
    <FileTable
      entries={shown}
      references={REFERENCES}
      reading={0}
      page={0}
      onPage={vi.fn()}
      onUpdate={(id: string, change: EntryEdit) => edit(id, (entry) => ({ ...entry, ...change }))}
      onPlace={vi.fn()}
      onPayer={vi.fn()}
      onConfirm={(id) => edit(id, confirmed)}
      onSplit={vi.fn()}
      onConfirmAll={vi.fn()}
      onRemove={(id) => setEntries((all) => all.filter((entry) => entry.id !== id))}
    />
  );
}

describe("focus after a row action", () => {
  it("moves to the same row's Remove once Keep, Upload anyway or Confirm has gone", async () => {
    render(<Acting initial={[row(1, { duplicate: true }), row(2, { toCheck: ["providerId"] })]} />);
    const user = userEvent.setup();

    await user.click(screen.getByRole("button", { name: "Keep visit-1.pdf" }));
    expect(screen.getByRole("button", { name: "Remove visit-1.pdf" })).toHaveFocus();

    await user.click(screen.getByRole("button", { name: "Confirm provider, date and place for visit-2.pdf" }));
    expect(screen.getByRole("button", { name: "Remove visit-2.pdf" })).toHaveFocus();
  });

  it("moves to the next row's Remove after Remove, and to the one before from the last row", async () => {
    render(<Acting initial={[row(1), row(2), row(3)]} />);
    const user = userEvent.setup();

    await user.click(screen.getByRole("button", { name: "Remove visit-2.pdf" }));
    expect(screen.getByRole("button", { name: "Remove visit-3.pdf" })).toHaveFocus();

    await user.click(screen.getByRole("button", { name: "Remove visit-3.pdf" }));
    expect(screen.getByRole("button", { name: "Remove visit-1.pdf" })).toHaveFocus();
  });

  it("moves to the next row when a confirmed row leaves a list of files to check", async () => {
    const toCheck: UploadEntry["toCheck"] = ["providerId"];
    render(<Acting initial={[row(1, { toCheck }), row(2, { toCheck })]} listed={(entry) => entry.toCheck.length > 0} />);

    await userEvent.setup().click(screen.getByRole("button", { name: "Confirm provider, date and place for visit-1.pdf" }));

    expect(screen.queryByText("visit-1.pdf")).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Remove visit-2.pdf" })).toHaveFocus();
  });
});
