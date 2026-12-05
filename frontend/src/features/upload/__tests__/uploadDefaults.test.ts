import { describe, expect, it } from "vitest";
import type { Provider } from "@/lib/api/types";
import { previewDefaults, startingEntry, visitTypeFor, withBatchDefaults } from "../uploadDefaults";
import { newEntry, type References, type UploadEntry } from "../uploadEntries";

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

function row(id: string, change: Partial<UploadEntry>): UploadEntry {
  return { ...newEntry(pdf(`${id}.pdf`), id), ...change };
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
  it("gives every file the only provider and payor, and leaves the place for page one", () => {
    expect(startingEntry(pdf("a.pdf"), "1", ONE)).toMatchObject({ providerId: "prov-1", placeCode: "", payerId: "payer-medicare", check: false });
    expect(startingEntry(pdf("a.pdf"), "1", TWO)).toMatchObject({ providerId: "", placeCode: "" });
  });
});

describe("withBatchDefaults", () => {
  it("fills a file page one left blank from the value every other file shares, and asks to check it", () => {
    const rows = [
      row("1", { providerId: "prov-1", serviceDate: "2026-11-25", placeCode: "31" }),
      row("2", { providerId: "prov-1", serviceDate: "2026-11-25", placeCode: "31" }),
      row("3", {}),
    ];
    const [, , guessed] = withBatchDefaults(rows, TWO);
    expect(guessed).toMatchObject({ providerId: "prov-1", serviceDate: "2026-11-25", placeCode: "31", payerId: "payer-medicare", check: true });
  });

  it("guesses nothing when the other files disagree, and takes the provider's usual place without asking", () => {
    const rows = [
      row("1", { providerId: "prov-1", serviceDate: "2026-11-25" }),
      row("2", { providerId: "prov-2", serviceDate: "2026-11-24" }),
      row("3", { providerId: "prov-1" }),
    ];
    const filled = withBatchDefaults(rows, TWO);
    expect(filled[2]).toMatchObject({ providerId: "prov-1", serviceDate: "", placeCode: "31", check: false });
    expect(filled[1]).toMatchObject({ placeCode: "", check: false });
  });

  it("fills nothing from one file when most files have no value", () => {
    const rows = [row("1", { serviceDate: "2026-11-25" }), row("2", {}), row("3", {})];
    expect(withBatchDefaults(rows, TWO).map((entry) => entry.serviceDate)).toEqual(["2026-11-25", "", ""]);
  });

  it("leaves files already uploaded alone", () => {
    const rows = [row("1", { providerId: "prov-1", serviceDate: "2026-11-25" }), row("2", { serverDuplicate: true })];
    expect(withBatchDefaults(rows, TWO)[1]).toMatchObject({ providerId: "", serviceDate: "" });
  });
});

describe("previewDefaults", () => {
  it("sets the visit type from the codes of the files just read, and keeps a type someone chose", () => {
    const rows = [row("1", { billed: "99203" }), row("2", { billed: "99203", visitType: "Established patient" }), row("3", { billed: "99213" })];
    expect(previewDefaults(rows, ["1", "2"], TWO).map((entry) => entry.visitType)).toEqual(["New patient", "Established patient", null]);
  });
});
