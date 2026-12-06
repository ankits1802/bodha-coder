import { describe, expect, it } from "vitest";
import type { Provider } from "@/lib/api/types";
import { startingEntry, withBatchDefaults } from "../uploadDefaults";
import { newEntry, type References, type UploadEntry } from "../uploadEntries";
import { visitTypeFor } from "../visitTypes";

function pdf(name: string): File {
  return new File([`%PDF ${name}`], name, { type: "application/pdf" });
}

function provider(id: string, placeCode: string | null, payer: string | null = null): Provider {
  return { id, name: `Provider ${id}`, credential: "MD", place_code: placeCode, payer, active: true } as Provider;
}

const PLACES = [
  { code: "11", name: "Office" },
  { code: "31", name: "Skilled nursing facility" },
];
const PAYERS = [{ id: "payer-medicare", name: "Medicare Part B", plan_type: "medicare" as const }];
const TWO: References = { providers: [provider("prov-1", "31", "payer-medicare"), provider("prov-2", null)], places: PLACES, payers: PAYERS };
const ONE: References = { ...TWO, providers: [provider("prov-1", "31", "payer-medicare")] };
const ALL_FIELDS = ["providerId", "serviceDate", "placeCode"];

function row(id: string, change: Partial<UploadEntry>): UploadEntry {
  return { ...newEntry(pdf(`${id}.pdf`), id), pageOne: "read", ...change };
}

function rows(...changes: Partial<UploadEntry>[]): UploadEntry[] {
  return changes.map((change, index) => row(String(index + 1), change));
}

describe("visitTypeFor", () => {
  it("reads new or established from the billed E/M code, and nothing from other codes", () => {
    expect(visitTypeFor("99204, I10")).toBe("New patient");
    expect(visitTypeFor("99214")).toBe("Established patient");
    expect(visitTypeFor("99393")).toBe("Established patient");
    expect(visitTypeFor("99309")).toBeNull();
    expect(visitTypeFor(null)).toBeNull();
  });
});

describe("startingEntry", () => {
  it("gives every file the only provider and payor as a guess, and leaves the place for page one", () => {
    expect(startingEntry(pdf("a.pdf"), "1", ONE)).toMatchObject({
      providerId: "prov-1",
      placeCode: "",
      payerId: "payer-medicare",
      guessed: ["providerId"],
      toCheck: [],
    });
    expect(startingEntry(pdf("a.pdf"), "1", TWO)).toMatchObject({ providerId: "", placeCode: "", guessed: [] });
  });
});

describe("withBatchDefaults", () => {
  it("fills a file page one left blank from what more than half the files read, and asks to check each guess", () => {
    const read = { providerId: "prov-1", serviceDate: "2026-11-25", placeCode: "31" };
    const [, , guessed] = withBatchDefaults(rows(read, read, {}), TWO);
    expect(guessed).toMatchObject({ ...read, payerId: "payer-medicare", guessed: ALL_FIELDS, toCheck: ALL_FIELDS });
  });

  it("prefers the place the files share over the provider's usual place", () => {
    const filled = withBatchDefaults(rows({ providerId: "prov-1", placeCode: "11" }, { providerId: "prov-1", placeCode: "11" }, { providerId: "prov-1" }), TWO);
    expect(filled[2]).toMatchObject({ placeCode: "11", guessed: ["placeCode"], toCheck: ["placeCode"] });
  });

  it("takes the provider's usual place without asking when no place has a majority", () => {
    const filled = withBatchDefaults(
      rows({ providerId: "prov-1", serviceDate: "2026-11-25" }, { providerId: "prov-2", serviceDate: "2026-11-24" }, { providerId: "prov-1" }),
      TWO,
    );
    expect(filled[2]).toMatchObject({ providerId: "prov-1", serviceDate: "", placeCode: "31", guessed: ["placeCode"], toCheck: [] });
    expect(filled[1]).toMatchObject({ placeCode: "", toCheck: [] });
  });

  it("asks to check the provider's usual place when it differs from the place most files read", () => {
    const office = { providerId: "prov-2", placeCode: "11" };
    const filled = withBatchDefaults(rows(office, office, office, { providerId: "prov-2", placeCode: "31" }, { providerId: "prov-1" }), TWO);
    expect(filled[4]).toMatchObject({ placeCode: "31", guessed: ["placeCode"], toCheck: ["placeCode"] });
  });

  it("fills nothing from one file when most files have no value", () => {
    const filled = withBatchDefaults(rows({ serviceDate: "2026-11-25" }, {}, {}), TWO);
    expect(filled.map((entry) => entry.serviceDate)).toEqual(["2026-11-25", "", ""]);
  });

  it("does not count an earlier guess as a vote", () => {
    const filled = withBatchDefaults(rows({ serviceDate: "2026-11-25" }, { serviceDate: "2026-11-25", guessed: ["serviceDate"] }, {}), TWO);
    expect(filled[2]).toMatchObject({ serviceDate: "", toCheck: [] });
  });

  it("asks to check an earlier guess that differs from what most files now read", () => {
    const nursing = { providerId: "prov-1", placeCode: "31" };
    const filled = withBatchDefaults(rows({ providerId: "prov-1", placeCode: "11", guessed: ["placeCode"] }, nursing, nursing), TWO);
    expect(filled[0]).toMatchObject({ placeCode: "11", toCheck: ["placeCode"] });
  });

  it("fills only files whose page one has been read", () => {
    const read = { providerId: "prov-1", serviceDate: "2026-11-25", placeCode: "31" };
    const filled = withBatchDefaults(rows(read, read, read, { pageOne: "reading" }), TWO);
    expect(filled[3]).toMatchObject({ providerId: "", serviceDate: "", placeCode: "", toCheck: [] });
  });

  it("leaves files already uploaded alone", () => {
    const filled = withBatchDefaults(rows({ providerId: "prov-1", serviceDate: "2026-11-25" }, { serverDuplicate: true }), TWO);
    expect(filled[1]).toMatchObject({ providerId: "", serviceDate: "" });
  });
});
