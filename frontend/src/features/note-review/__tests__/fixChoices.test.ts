import { describe, expect, it, vi } from "vitest";
import type { FixItem } from "@/lib/api/types";
import { fixChoices, fixRowKey, fixSource, fixesIn, includedFixes, leaveParam, leftOutKeys, toggledKey } from "../fixChoices";

const GAP: FixItem = { key: "gap-1", group: "specificity", text: "Anxiety without its type", finding_key: "gap-1", asked: false };
const MEAT: FixItem = { key: "meat:dx:R52", group: "necessity", text: "Please document how you treated pain at this visit.", finding_key: "dx:R52", asked: false };
const SENT: FixItem = { key: "finding:0", group: "finding", text: "A medication is not addressed", finding_key: "finding:0", asked: true };
const SIGNATURE: FixItem = { key: "required:Signature, date and time", group: "missing", text: "Not found in the note: Signature, date and time.", finding_key: null, asked: false };

describe("what goes to the provider", () => {
  it("includes every item by default and leaves out only what was asked already or left out", () => {
    expect(includedFixes([GAP, MEAT, SENT], new Set())).toEqual([GAP, MEAT]);
    expect(includedFixes([GAP, MEAT, SENT], new Set(["gap-1"]))).toEqual([MEAT]);
  });

  it("keeps the items left out in one address parameter, even keys with commas", () => {
    const keys = new Set([SIGNATURE.key, GAP.key]);
    const param = leaveParam(keys);
    expect(param).toBe("gap-1,required%3ASignature%2C%20date%20and%20time");
    expect(leftOutKeys(param)).toEqual(keys);
    expect(leaveParam(new Set())).toBeNull();
    expect(leftOutKeys(null)).toEqual(new Set());
  });

  it("toggles one item in or out and writes the change to the address", () => {
    expect(toggledKey(new Set(["gap-1"]), "gap-1")).toEqual(new Set());
    expect(toggledKey(new Set(), "gap-1")).toEqual(new Set(["gap-1"]));
    const update = vi.fn();
    fixChoices({ get: () => "gap-1", update }).toggle(MEAT.key);
    expect(update).toHaveBeenCalledWith({ leave: "gap-1,meat%3Adx%3AR52" });
  });

  it("names where each item comes from and the row that holds it", () => {
    expect(fixSource(MEAT)).toBe("meat");
    expect(fixSource(GAP)).toBe("specificity");
    expect(fixRowKey(GAP)).toBe("fix:gap-1");
    expect(fixesIn([GAP, MEAT, SENT], "necessity")).toEqual([MEAT]);
  });
});
