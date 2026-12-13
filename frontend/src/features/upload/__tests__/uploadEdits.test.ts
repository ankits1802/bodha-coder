import { describe, expect, it } from "vitest";
import type { FilePreview, Provider } from "@/lib/api/types";
import { afterPageOne, applyPreview, confirmed, edited, placed } from "../uploadEdits";
import { countOnPageOne, entryStatus, includedEntries, newEntry, type References, type UploadEntry } from "../uploadEntries";
import { CODE_SETS } from "./uploadFixtures";

function pdf(name: string): File {
  return new File([`%PDF ${name}`], name, { type: "application/pdf" });
}

function provider(id: string, placeCode: string | null): Provider {
  return { id, name: `Provider ${id}`, credential: "MD", place_code: placeCode, payer: null, active: true } as Provider;
}

const REFERENCES: References = {
  providers: [provider("prov-1", "11"), provider("prov-2", "31"), provider("prov-3", "99")],
  places: [
    { code: "11", name: "Office" },
    { code: "31", name: "Skilled nursing facility" },
  ],
  payers: [],
  codeSets: CODE_SETS,
};

function entry(id: string, change: Partial<UploadEntry> = {}): UploadEntry {
  return { ...newEntry(pdf(`${id}.pdf`), id), ...change };
}

function placedEntry(change: Partial<UploadEntry> = {}): UploadEntry {
  return entry("1", { providerId: "prov-1", serviceDate: "2026-11-25", placeCode: "11", billed: "99213", pageOne: "read", ...change });
}

function preview(change: Partial<FilePreview>): FilePreview {
  return {
    file_name: "a.pdf",
    cpt: null,
    duplicate: false,
    same_visits: [],
    provider_id: null,
    service_date: null,
    code_set_gap: null,
    place_code: null,
    place_read: false,
    patient_name: null,
    confidence: { provider: 0, service_date: 0, place: 0, patient: 0 },
    overall: 0,
    to_check: [],
    payer_id: null,
    payer_confidence: 0,
    payer_confident: false,
    ...change,
  };
}

function readOne(row: UploadEntry, change: Partial<FilePreview>): UploadEntry {
  const [read] = applyPreview([row], [row.id], [preview(change)], REFERENCES);
  if (!read) throw new Error("no entry");
  return read;
}

describe("applyPreview", () => {
  it("fills provider, date, place, patient and codes from page one and marks each field read without confidence to check", () => {
    const found = { provider_id: "prov-2", service_date: "2026-11-24", place_code: "31", place_read: true };
    const sure = readOne(entry("1"), { ...found, patient_name: "Ruth Abernathy", cpt: "99309" });
    expect(sure).toMatchObject({ providerId: "prov-2", serviceDate: "2026-11-24", placeCode: "31", patientName: "Ruth Abernathy", billed: "99309", toCheck: [], pageOne: "read" });
    expect(entryStatus(sure)).toBe("ready");
    const unsure = readOne(entry("2"), { ...found, service_date: null, to_check: ["provider", "service_date"], duplicate: true });
    expect(unsure).toMatchObject({ providerId: "prov-2", serviceDate: "", toCheck: ["providerId"], serverDuplicate: true });
    expect(entryStatus(unsure)).toBe("uploaded");
    expect(entryStatus({ ...unsure, serverDuplicate: false, serviceDate: "2026-11-24" })).toBe("check");
  });

  it("leaves out a file whose date no code set reaches until its date is changed", () => {
    const reason = "No code set for dates of service before 1 Oct 2022";
    const old = readOne(entry("1"), { provider_id: "prov-1", service_date: "2022-03-14", place_code: "11", place_read: true, cpt: "99214", code_set_gap: reason });
    expect(old.codeSetGap).toEqual({ serviceDate: "2022-03-14", reason });
    expect(entryStatus(old)).toBe("noCodeSet");
    expect(includedEntries([old])).toEqual([]);
    expect(entryStatus(placed(old, { serviceDate: "2022-10-14" }, REFERENCES))).toBe("ready");
  });

  it("takes no place from page one unless the page names it", () => {
    expect(readOne(entry("1"), { provider_id: "prov-2", place_code: "31", place_read: false }).placeCode).toBe("");
  });

  it("never overwrites what a person chose, and replaces a guess with what page one reads", () => {
    const chosen = readOne(entry("1", { providerId: "prov-3", billed: "99213" }), { provider_id: "prov-1", cpt: "99215", service_date: "2026-11-20" });
    expect(chosen).toMatchObject({ providerId: "prov-3", billed: "99213", serviceDate: "2026-11-20" });
    const guess = readOne(entry("2", { providerId: "prov-1", guessed: ["providerId"] }), { provider_id: "prov-2" });
    expect(guess).toMatchObject({ providerId: "prov-2", guessed: [] });
  });

  it("leaves the visit type to the server unless someone chose one", () => {
    expect(readOne(entry("1"), { cpt: "99203" }).visitType).toBeNull();
    const chosen = entry("2", { visitType: "Established patient", visitTypeChosen: true });
    expect(readOne(chosen, { cpt: "99304" }).visitType).toBe("Established patient");
  });
});

describe("placed", () => {
  it("clears the check of the field a person changed and keeps the others", () => {
    const row = placedEntry({ guessed: ["serviceDate", "placeCode"], toCheck: ["serviceDate", "placeCode"] });
    expect(placed(row, { serviceDate: "2026-11-26" }, REFERENCES)).toMatchObject({ serviceDate: "2026-11-26", guessed: ["placeCode"], toCheck: ["placeCode"] });
  });

  it("brings the chosen provider's usual place in place of a guessed one", () => {
    const row = placedEntry({ guessed: ["placeCode"], toCheck: ["placeCode"] });
    expect(placed(row, { providerId: "prov-2" }, REFERENCES)).toMatchObject({ providerId: "prov-2", placeCode: "31", guessed: ["placeCode"], toCheck: [] });
    expect(placed(row, { providerId: "prov-3" }, REFERENCES)).toMatchObject({ providerId: "prov-3", placeCode: "11", toCheck: ["placeCode"] });
  });

  it("never replaces a place page one read or a person chose", () => {
    expect(placed(placedEntry(), { providerId: "prov-2" }, REFERENCES).placeCode).toBe("11");
    expect(placed(placedEntry(), { providerId: "prov-2", placeCode: "31" }, REFERENCES).placeCode).toBe("31");
  });
});

describe("edited", () => {
  it("keeps a visit type someone chose when the billed codes change, and guesses none itself", () => {
    const row = placedEntry();
    expect(edited(row, { billed: "99203" })).toMatchObject({ visitType: null, visitTypeChosen: false });
    const chosen = edited(row, { visitType: "Initial visit" });
    expect(edited(chosen, { billed: "99309" })).toMatchObject({ visitType: "Initial visit", visitTypeChosen: true });
  });
});

describe("confirmed", () => {
  it("turns every guess into a confirmed value", () => {
    const row = confirmed(placedEntry({ guessed: ["providerId", "placeCode"], toCheck: ["placeCode"] }));
    expect(row).toMatchObject({ guessed: [], toCheck: [] });
    expect(entryStatus(row)).toBe("ready");
  });
});

describe("afterPageOne", () => {
  it("keeps a refused file out of the upload with the server's reason, and leaves an unread one to fill in", () => {
    const rows = [entry("big"), entry("lost"), entry("other")];
    const refused = afterPageOne(rows, ["big"], { kind: "refused", reason: "Big.pdf is larger than 40 MB" }, REFERENCES);
    const after = afterPageOne(refused, ["lost"], { kind: "unread" }, REFERENCES);
    expect(after.map((row) => [row.id, row.pageOne, row.refusal, entryStatus(row)])).toEqual([
      ["big", "refused", "Big.pdf is larger than 40 MB", "refused"],
      ["lost", "unread", null, "check"],
      ["other", "reading", null, "check"],
    ]);
    expect(includedEntries(after).map((row) => row.id)).toEqual(["lost", "other"]);
    expect([countOnPageOne(after, "reading"), countOnPageOne(after, "unread")]).toEqual([1, 1]);
  });
});
