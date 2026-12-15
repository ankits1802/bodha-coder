import { describe, expect, it } from "vitest";
import { fixRuns, listedWords } from "../fixListing";

const GAP_LEAD = "Please document any further detail you can confirm about these diagnoses:";
const FINDING_LEAD = "Please review and document, if they apply to this visit:";

function item(id: string, lead: string | null) {
  return { id, listing: lead ? { lead, label: `label ${id}` } : null };
}

describe("items listed under one sentence", () => {
  it("puts items that share a lead-in under it once, in the order they came", () => {
    const runs = fixRuns([item("a", GAP_LEAD), item("b", GAP_LEAD), item("c", FINDING_LEAD)], (entry) => entry.listing);

    expect(runs.map((run) => [run.lead, run.items.map((entry) => entry.id)])).toEqual([
      [GAP_LEAD, ["a", "b"]],
      [FINDING_LEAD, ["c"]],
    ]);
  });

  it("keeps an item with no lead-in on its own, even beside another such item", () => {
    const runs = fixRuns([item("a", null), item("b", null), item("c", GAP_LEAD)], (entry) => entry.listing);

    expect(runs.map((run) => [run.lead, run.items.map((entry) => entry.id)])).toEqual([
      [null, ["a"]],
      [null, ["b"]],
      [GAP_LEAD, ["c"]],
    ]);
  });

  it("starts the lead-in again after an item that stands alone", () => {
    const runs = fixRuns([item("a", GAP_LEAD), item("b", null), item("c", GAP_LEAD)], (entry) => entry.listing);

    expect(runs.map((run) => run.lead)).toEqual([GAP_LEAD, null, GAP_LEAD]);
  });

  it("shows a listed item by its label and any other item by its own words", () => {
    expect(listedWords(item("a", GAP_LEAD), "the whole sentence")).toBe("label a");
    expect(listedWords(item("b", null), "the whole sentence")).toBe("the whole sentence");
  });
});
