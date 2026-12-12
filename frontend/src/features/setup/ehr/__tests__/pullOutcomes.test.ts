import { describe, expect, it } from "vitest";
import type { EhrDocument, EhrPullRun } from "@/lib/api/types";
import { documentSummary, runSummary } from "../pullOutcomes";
import { DOCUMENTS, RUNS } from "./ehrFixtures";

const FINISHED = RUNS.items[1] as EhrPullRun;
const REFUSED = DOCUMENTS.items[0] as EhrDocument;
const FIFTY_TWO_MB = 52 * 1024 * 1024;

describe("why a pull continues next time", () => {
  it.each([
    ["documents", 200, "Continues next pull: Stopped at 200 documents"],
    ["pages", 200, "Continues next pull: Stopped at 200 result pages"],
    ["time", 600, "Continues next pull: Stopped after 10 minutes"],
  ] as const)("names the %s limit it reached", (stoppedBy, limit, summary) => {
    expect(runSummary({ ...FINISHED, outcome: "partial", stopped_by: stoppedBy, stop_limit: limit })).toBe(summary);
  });

  it("says nothing more for a pull that finished", () => {
    expect(runSummary(FINISHED)).toBe("Finished");
  });
});

describe("a document refused as too large", () => {
  it("gives the size the EHR offered and the limit", () => {
    const large = { ...REFUSED, reason: "too_large" as const, file_bytes: FIFTY_TWO_MB };
    expect(documentSummary(large, 40)).toBe("Refused: Too large (52 MB, limit 40 MB)");
  });

  it("gives the limit alone when the EHR did not say the size", () => {
    expect(documentSummary({ ...REFUSED, reason: "too_large", file_bytes: null }, 40)).toBe("Refused: Too large (over the 40 MB limit)");
  });

  it("keeps every other reason as it was", () => {
    expect(documentSummary(REFUSED, 40)).toBe("Refused: No provider with this NPI");
  });
});
