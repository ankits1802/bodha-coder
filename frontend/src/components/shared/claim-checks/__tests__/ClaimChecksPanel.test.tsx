import { render, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { getClaimChecks } from "@/lib/api/claimChecks";
import { ApiError } from "@/lib/api/errors";
import type { ClaimChecks } from "@/lib/api/types";
import { ClaimChecksPanel } from "../ClaimChecksPanel";
import { claimCheckItems, claimCheckSummary } from "../claimCheckItems";
import { useClaimChecks } from "../useClaimChecks";

vi.mock("@/lib/api/claimChecks", () => ({ getClaimChecks: vi.fn() }));

const CHECKS: ClaimChecks = {
  ncci: { quarter: "2026Q4", covers: true },
  edits: [
    { kind: "ptp", column1: "20610", column2: "99214", modifier_allowed: true, bypassed_by: null },
    { kind: "ptp", column1: "11042", column2: "99213", modifier_allowed: true, bypassed_by: "59" },
    { kind: "ptp", column1: "36415", column2: "36591", modifier_allowed: false, bypassed_by: null },
    { kind: "mue", code: "96127", units: 5, limit: 2, mai: 3 },
    { kind: "aoc", code: "99292", primaries: ["99291"] },
  ],
  payer: { name: "Medicare Part B", plan_type: "medicare" },
  payer_flags: [{ rule: "complexity_with_25", severity: "denial", codes: ["99214-25", "G2211"] }],
};

function Checks({ noteId, claim }: { noteId: string; claim: string[] }) {
  return <ClaimChecksPanel checks={useClaimChecks(noteId, claim)} />;
}

function rows(): HTMLElement[] {
  return within(screen.getByRole("list", { name: "Claim checks" })).getAllByRole("listitem");
}

describe("ClaimChecksPanel", () => {
  it("lists each edit and payor flag with a dot and a word", async () => {
    vi.mocked(getClaimChecks).mockResolvedValue(CHECKS);
    render(<Checks noteId="note-1" claim={["99214", "20610"]} />);

    expect(await screen.findByText("Bypassed with 59")).toBeInTheDocument();
    const listed = rows();
    expect(listed).toHaveLength(6);
    expect(listed[0]).toHaveTextContent("2061099214Modifier allowedCannot be billed together");
    expect(listed[1]).toHaveTextContent("1104299213Bypassed with 59");
    expect(listed[2]).toHaveTextContent("3641536591Cannot be billed together");
    expect(listed[2]).not.toHaveTextContent("Modifier allowed");
    expect(listed[3]).toHaveTextContent("96127 ×5Units over limit (MUE 2)");
    expect(listed[4]).toHaveTextContent("99292Add-on without its primary");
    expect(listed[5]).toHaveTextContent("99214-25G2211Complexity add-on not paid with 25");
    expect(getClaimChecks).toHaveBeenCalledWith("note-1");
  });

  it("says when the claim is clean and the payor is not set", async () => {
    vi.mocked(getClaimChecks).mockResolvedValue({ ...CHECKS, edits: [], payer: null, payer_flags: [] });
    render(<Checks noteId="note-2" claim={["99213"]} />);

    expect(await screen.findByText("No claim edits")).toBeInTheDocument();
    expect(screen.getByText("Payor not set")).toBeInTheDocument();
  });

  it("shows the error with a retry", async () => {
    vi.mocked(getClaimChecks).mockRejectedValue(new ApiError(404, "not_found", "note not found"));
    render(<Checks noteId="note-3" claim={[]} />);

    expect(await screen.findByRole("alert")).toHaveTextContent("Note not found");
    expect(screen.getByRole("button", { name: "Try again" })).toBeInTheDocument();
  });

  it("shows loading until the checks arrive", () => {
    vi.mocked(getClaimChecks).mockReturnValue(new Promise(() => {}));
    render(<Checks noteId="note-4" claim={[]} />);

    expect(screen.getByText("Checking the claim")).toBeInTheDocument();
  });
});

describe("claimCheckSummary", () => {
  it("names the one edit, counts several, and says when the claim is clean", () => {
    expect(claimCheckSummary(CHECKS)).toBe("5 claim edits");
    expect(claimCheckSummary({ ...CHECKS, edits: [], payer_flags: [{ rule: "g2211_replaced", severity: "denial", codes: ["G2211"] }] })).toBe(
      "G2211 replaced by modifier B1",
    );
    expect(claimCheckSummary({ ...CHECKS, edits: [], payer_flags: [] })).toBe("No claim edits");
    expect(claimCheckSummary({ ...CHECKS, edits: [], payer_flags: [], payer: null })).toBe("No claim edits");
  });
});

describe("claimCheckItems", () => {
  it("names the quarter when the date of service is outside the loaded NCCI tables", () => {
    const items = claimCheckItems({ ...CHECKS, ncci: { quarter: "2026Q4", covers: false }, edits: [], payer_flags: [] });
    expect(items.map((item) => [item.tone, item.status])).toEqual([["neutral", "NCCI 2026Q4 not loaded for this date"]]);
  });

  it("gives denials the bad tone, risks the warning tone and reminders a neutral tone", () => {
    const items = claimCheckItems({
      ...CHECKS,
      edits: [],
      payer_flags: [
        { rule: "g2211_replaced", severity: "denial", codes: ["G2211"] },
        { rule: "level_downcode_risk", severity: "risk", codes: ["99214"] },
        { rule: "nursing_incident_to", severity: "reminder", codes: ["99309"] },
      ],
    });
    expect(items.map((item) => [item.tone, item.status])).toEqual([
      ["bad", "G2211 replaced by modifier B1"],
      ["warn", "Payor may lower the level; document MDM"],
      ["neutral", "No incident-to in a skilled nursing facility"],
    ]);
  });

  it("names the earlier initial visit of the same stay and the subsequent code to bill instead", () => {
    const items = claimCheckItems({
      ...CHECKS,
      edits: [],
      payer_flags: [
        { rule: "initial_visit_repeated", severity: "risk", codes: ["99305"], earlier: "2026-11-02", suggested: "99309" },
      ],
    });
    expect(items.map((item) => [item.tone, item.status, item.codes, item.detail])).toEqual([
      [
        "warn",
        "Initial visit already billed this stay",
        ["99305"],
        "Earlier initial visit 2 Nov 2026 · Bill 99309 unless readmitted",
      ],
    ]);
  });

  it("names the visits billed the same day for the same patient", () => {
    const items = claimCheckItems({
      ...CHECKS,
      edits: [],
      payer_flags: [{ rule: "admission_same_day", severity: "denial", codes: ["99305"], others: ["99214"] }],
    });
    expect(items.map((item) => [item.tone, item.status, item.detail])).toEqual([
      ["bad", "Initial nursing facility visit includes same-day visits", "Also that day: 99214"],
    ]);
  });
});
