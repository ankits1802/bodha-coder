import { describe, expect, it } from "vitest";
import {
  blockers,
  blockingField,
  canStartUpload,
  makeUploadForm,
  newEntry,
  readyEntries,
  sharedValue,
  withDuplicates,
  type UploadEntry,
} from "../uploadEntries";

function pdf(name: string, body = "%PDF-1.7 note"): File {
  return new File([body], name, { type: "application/pdf" });
}

const PLACED = { providerId: "prov-1", serviceDate: "2026-11-25", placeCode: "11" };

function entry(file: File, id: string, change: Partial<UploadEntry> = {}): UploadEntry {
  return { ...newEntry(file, id), ...PLACED, ...change };
}

describe("makeUploadForm", () => {
  it("sends the default visit type and one detail per file with its own provider, date and place, in file order", () => {
    const entries = [
      entry(pdf("2026-11-25 - REYES MARISOL - 99215.pdf"), "1", { billed: " 99215, I10 ", payerId: "payer-medicare" }),
      entry(pdf("scan_0042.pdf", "%PDF other"), "2", { providerId: "prov-2", serviceDate: "2026-11-24", placeCode: "31" }),
      entry(pdf("2026-11-25 - OKONKWO DAVID - 99204.pdf", "%PDF third"), "3", { billed: "99204", visitType: "New patient" }),
    ];
    const form = makeUploadForm("Established patient", entries);
    expect(form.get("visit_type")).toBe("Established patient");
    expect(form.get("provider_id")).toBeNull();
    expect(JSON.parse(String(form.get("details")))).toEqual([
      { billed: "99215, I10", visit_type: null, provider_id: "prov-1", service_date: "2026-11-25", place_code: "11", payer: "payer-medicare", upload_anyway: false },
      { billed: null, visit_type: null, provider_id: "prov-2", service_date: "2026-11-24", place_code: "31", payer: null, upload_anyway: false },
      { billed: "99204", visit_type: "New patient", provider_id: "prov-1", service_date: "2026-11-25", place_code: "11", payer: null, upload_anyway: false },
    ]);
    expect((form.getAll("files") as File[]).map((file) => file.name)).toEqual([
      "2026-11-25 - REYES MARISOL - 99215.pdf",
      "scan_0042.pdf",
      "2026-11-25 - OKONKWO DAVID - 99204.pdf",
    ]);
  });

  it("keeps the date of service as the calendar date chosen, with no time zone shift", () => {
    const form = makeUploadForm("Established patient", [entry(pdf("a.pdf"), "1", { serviceDate: "2026-12-31" })]);
    const details = JSON.parse(String(form.get("details"))) as { service_date: string }[];
    expect(details.map((detail) => detail.service_date)).toEqual(["2026-12-31"]);
  });

  it("leaves out duplicates the user did not keep and files already uploaded, keeping details aligned with files", () => {
    const kept = withDuplicates([entry(pdf("chen.pdf"), "1", { billed: "99214" }), entry(pdf("chen.pdf"), "2", { billed: "99214" })]);
    const form = makeUploadForm("Established patient", [...kept, entry(pdf("old.pdf", "%PDF old"), "3", { serverDuplicate: true })]);
    expect((form.getAll("files") as File[]).map((file) => file.name)).toEqual(["chen.pdf"]);
    expect(JSON.parse(String(form.get("details")))).toHaveLength(1);

    const keepBoth = kept.map((item) => (item.id === "2" ? { ...item, keep: true } : item));
    expect((makeUploadForm("Established patient", keepBoth).getAll("files") as File[]).length).toBe(2);
  });
});

describe("sharedValue", () => {
  it("shows the shared value of all files, or nothing when they differ", () => {
    const rows = [entry(pdf("a.pdf"), "1"), entry(pdf("b.pdf", "%PDF b"), "2", { placeCode: "31" })];
    expect(sharedValue(rows, "providerId")).toBe("prov-1");
    expect(sharedValue(rows, "placeCode")).toBe("");
  });
});

describe("canStartUpload", () => {
  it("refuses while a file has no provider, date or place, a billed code is invalid or a value is still to check", () => {
    const valid = [entry(pdf("a.pdf"), "1", { billed: "99213" })];
    expect(canStartUpload(valid)).toBe(true);
    expect(canStartUpload([...valid, entry(pdf("b.pdf", "%PDF b"), "2", { providerId: "" })])).toBe(false);
    expect(canStartUpload([entry(pdf("a.pdf"), "1", { serviceDate: "2026-02-30" })])).toBe(false);
    expect(canStartUpload([entry(pdf("a.pdf"), "1", { placeCode: "" })])).toBe(false);
    expect(canStartUpload([entry(pdf("a.pdf"), "1", { billed: "9921" })])).toBe(false);
    expect(canStartUpload([entry(pdf("a.pdf"), "1", { toCheck: ["placeCode"], guessed: ["placeCode"] })])).toBe(false);
  });
});

describe("blockers", () => {
  const rows = [
    entry(pdf("ready.pdf"), "1", { billed: "99213" }),
    entry(pdf("guess.pdf", "%PDF guess"), "2", { toCheck: ["serviceDate", "placeCode"] }),
    entry(pdf("blank.pdf", "%PDF blank"), "3", { serviceDate: "" }),
    entry(pdf("code.pdf", "%PDF code"), "4", { billed: "9921" }),
    entry(pdf("old.pdf", "%PDF old"), "5", { serverDuplicate: true, toCheck: ["providerId"] }),
  ];

  it("lists rows to place, to check and to fix, and counts only the rest as ready", () => {
    const blocked = blockers(rows);
    expect([blocked.placement, blocked.check, blocked.fix].map((list) => list.map((row) => row.id))).toEqual([["3"], ["2"], ["4"]]);
    expect(readyEntries(rows).map((row) => row.id)).toEqual(["1"]);
  });

  it("names the field Show goes to: the missing one, then the billed codes, then the first to check", () => {
    expect(rows.map(blockingField)).toEqual([null, "serviceDate", "serviceDate", "billed", "providerId"]);
  });
});
