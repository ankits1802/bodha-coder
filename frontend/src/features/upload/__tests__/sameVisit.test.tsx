import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { CODER } from "@/features/queue/__tests__/fixtures";
import type { PreviewSameVisit, Provider } from "@/lib/api/types";
import { clearSession, setSession } from "@/lib/session/store";
import { FileTable } from "../components/FileTable";
import { UploadDone } from "../components/UploadDone";
import { placed } from "../uploadEdits";
import { entryStatus, makeUploadForm, newEntry, sameVisitOf, type References, type UploadEntry } from "../uploadEntries";
import { CODE_SETS } from "./uploadFixtures";

const REFERENCES: References = {
  providers: [{ id: "prov-1", name: "Elena Varga", credential: "MD", place_code: "11", payer: null } as Provider],
  places: [{ code: "11", name: "Office" }],
  payers: [],
  codeSets: CODE_SETS,
};
const HELD: PreviewSameVisit = { note_id: "note-9", provider_id: "prov-1", service_date: "2026-11-25", file_name: "visit.pdf" };
const FLAG_ONLY: PreviewSameVisit = { note_id: null, provider_id: "prov-1", service_date: "2026-11-25", file_name: null };
const OTHER_VISIT: PreviewSameVisit = { note_id: "note-7", provider_id: "prov-2", service_date: "2026-11-25", file_name: "other.pdf" };

function rescan(change: Partial<UploadEntry> = {}): UploadEntry {
  const file = new File(["%PDF rescan"], "rescan.pdf", { type: "application/pdf" });
  const placed = { providerId: "prov-1", serviceDate: "2026-11-25", placeCode: "11", billed: "99214", pageOne: "read" as const };
  return { ...newEntry(file, "file-1"), ...placed, sameVisits: [HELD], ...change };
}

function sentDetails(entries: UploadEntry[]): unknown[] {
  return JSON.parse(String(makeUploadForm("Established patient", entries).get("details"))) as unknown[];
}

describe("a file of a visit already uploaded", () => {
  it("is left out while its provider and date of service are the earlier note's", () => {
    expect(entryStatus(rescan())).toBe("sameVisit");
    expect(sameVisitOf(rescan())).toEqual(HELD);
    expect(sentDetails([rescan()])).toEqual([]);
  });

  it("is not a same visit under another provider or date of service", () => {
    expect(entryStatus(rescan({ providerId: "prov-2" }))).toBe("ready");
    expect(entryStatus(rescan({ serviceDate: "2026-11-24" }))).toBe("ready");
  });

  it("goes with the upload, marked, once the person uploads it anyway", () => {
    const anyway = rescan({ uploadAnyway: true });
    expect(entryStatus(anyway)).toBe("ready");
    expect(sentDetails([anyway])).toEqual([expect.objectContaining({ provider_id: "prov-1", upload_anyway: true })]);
  });

  it("an identical file already uploaded stays Already uploaded", () => {
    expect(entryStatus(rescan({ serverDuplicate: true }))).toBe("uploaded");
  });

  it("asks again once the row moves to another provider or date of service, and not for another place", () => {
    const anyway = rescan({ uploadAnyway: true, sameVisits: [HELD, OTHER_VISIT] });
    const moved = placed(anyway, { providerId: "prov-2" }, REFERENCES);
    expect([moved.uploadAnyway, entryStatus(moved)]).toEqual([false, "sameVisit"]);
    expect(placed(anyway, { serviceDate: "2026-11-24" }, REFERENCES).uploadAnyway).toBe(false);
    expect(placed(anyway, { providerId: "prov-1" }, REFERENCES).uploadAnyway).toBe(true);
    expect(placed(anyway, { placeCode: "31" }, REFERENCES).uploadAnyway).toBe(true);
  });

  it("is still a same visit when only a flag says so, without naming the note", () => {
    expect(entryStatus(rescan({ sameVisits: [FLAG_ONLY] }))).toBe("sameVisit");
  });
});

describe("the same visit in the file table", () => {
  beforeEach(() => setSession({ access_token: "token", user: CODER }));
  afterEach(() => clearSession());

  it("names the earlier note without a link for a viewer, who cannot open notes", () => {
    setSession({ access_token: "token", user: { ...CODER, role: "viewer" } });
    const actions = { onUpdate: vi.fn(), onPlace: vi.fn(), onPayer: vi.fn(), onConfirm: vi.fn(), onSplit: vi.fn(), onRemove: vi.fn(), onConfirmAll: vi.fn() };
    render(<FileTable entries={[rescan()]} references={REFERENCES} reading={0} page={0} onPage={vi.fn()} {...actions} />);

    expect(screen.getByText("visit.pdf")).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "visit.pdf" })).not.toBeInTheDocument();
  });

  it("names the earlier note with a link and offers Upload anyway", async () => {
    const onUpdate = vi.fn();
    const actions = { onUpdate, onPlace: vi.fn(), onPayer: vi.fn(), onConfirm: vi.fn(), onSplit: vi.fn(), onRemove: vi.fn(), onConfirmAll: vi.fn() };
    render(<FileTable entries={[rescan()]} references={REFERENCES} reading={0} page={0} onPage={vi.fn()} {...actions} />);

    const line = screen.getByText("rescan.pdf").closest("tr");
    if (!line) throw new Error("no row for rescan.pdf");
    expect(line).toHaveTextContent("Same visit as visit.pdf");
    expect(within(line).getByRole("link", { name: "visit.pdf" })).toHaveAttribute("href", "/notes/note-9");
    expect(screen.getByText("1 same visit")).toBeInTheDocument();
    expect(within(line).queryByRole("textbox", { name: "Billed codes for rescan.pdf" })).not.toBeInTheDocument();
    expect(within(line).getByRole("combobox", { name: "Provider for rescan.pdf" })).toBeEnabled();
    expect(within(line).getByRole("textbox", { name: "Date of service for rescan.pdf" })).toBeEnabled();

    await userEvent.setup().click(within(line).getByRole("button", { name: "Upload anyway, rescan.pdf" }));

    expect(onUpdate).toHaveBeenCalledWith("file-1", { uploadAnyway: true });
  });

  it("names no note when only a flag says it is the same visit", () => {
    const actions = { onUpdate: vi.fn(), onPlace: vi.fn(), onPayer: vi.fn(), onConfirm: vi.fn(), onSplit: vi.fn(), onRemove: vi.fn(), onConfirmAll: vi.fn() };
    render(<FileTable entries={[rescan({ sameVisits: [FLAG_ONLY] })]} references={REFERENCES} reading={0} page={0} onPage={vi.fn()} {...actions} />);

    const line = screen.getByText("rescan.pdf").closest("tr");
    if (!line) throw new Error("no row for rescan.pdf");
    expect(within(line).getByText("Same visit")).toBeInTheDocument();
    expect(within(line).queryByRole("link")).not.toBeInTheDocument();
    expect(within(line).getByRole("button", { name: "Upload anyway, rescan.pdf" })).toBeInTheDocument();
  });

  it("reports the files the upload left out as the same visit", () => {
    const result = { accepted: ["a.pdf"], batch_id: "b1", batch_ids: ["b1"], run_id: "run-1", duplicates: [], same_visits: ["rescan.pdf"], outside_codes: [] };
    render(<UploadDone result={result} onMore={vi.fn()} />);
    expect(screen.getByText("Same visit, left out: rescan.pdf")).toBeInTheDocument();
  });
});
