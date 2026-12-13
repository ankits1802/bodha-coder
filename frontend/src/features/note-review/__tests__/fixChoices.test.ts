import { describe, expect, it } from "vitest";
import type { FixItem } from "@/lib/api/types";
import { askCount, fixRowKey, fixSource, fixTally, fixesIn, includedFixes, isLeftOut, noteFixes, prefilledFixes } from "../fixChoices";

const GAP: FixItem = { key: "gap-1", group: "specificity", text: "Anxiety without its type", finding_key: "gap-1", asked: false, left_out: false };
const MEAT: FixItem = { key: "meat:dx:R52", group: "necessity", text: "Please document how you treated pain at this visit.", finding_key: "dx:R52", asked: false, left_out: false };
const SENT: FixItem = { key: "finding:0", group: "finding", text: "A medication is not addressed", finding_key: "finding:0", asked: true, left_out: false };
const LEFT: FixItem = { ...GAP, key: "gap-2", left_out: true };

function many(count: number): FixItem[] {
  return Array.from({ length: count }, (_, index) => ({ ...GAP, key: `gap-${index}` }));
}

describe("what goes to the provider", () => {
  it("includes every item by default and leaves out only what was asked already or what the server keeps left out", () => {
    expect(includedFixes([GAP, MEAT, SENT])).toEqual([GAP, MEAT]);
    expect(includedFixes([GAP, MEAT, LEFT])).toEqual([GAP, MEAT]);
    expect(isLeftOut(LEFT)).toBe(true);
    expect(isLeftOut({ ...LEFT, asked: true })).toBe(false);
  });

  it("reads a note from a server without items to fix as having none", () => {
    expect(noteFixes({})).toEqual([]);
    expect(isLeftOut({ ...GAP, left_out: undefined as unknown as boolean })).toBe(false);
  });

  it("prefills at most ten items and counts the ask the same way the dialog will", () => {
    expect(prefilledFixes(many(12))).toHaveLength(10);
    expect(askCount(2, many(12))).toBe(12);
    expect(askCount(1, [GAP, SENT, LEFT])).toBe(2);
  });

  it("counts asked items as included and items left out as not, against every item listed", () => {
    expect(fixTally([GAP, SENT, LEFT], { total: 2, included: 1, toSend: 0 })).toEqual({ total: 5, included: 3, toSend: 1 });
  });

  it("names where each item comes from and the row that holds it", () => {
    expect(fixSource(MEAT)).toBe("meat");
    expect(fixSource(GAP)).toBe("specificity");
    expect(fixRowKey(GAP)).toBe("fix:gap-1");
    expect(fixesIn([GAP, MEAT, SENT], "necessity")).toEqual([MEAT]);
  });
});
