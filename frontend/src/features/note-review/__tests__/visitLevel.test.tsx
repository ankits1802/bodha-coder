import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { SummaryPanel } from "../components/SummaryPanel";
import { VisitLevelCard } from "../components/VisitLevelCard";
import { QuoteFocusContext } from "../quoteFocus";
import { supportedBecause, visitLevel } from "../visitLevel";
import { finding, noteDetail } from "./fixtures";

const ROWS = [
  { element: "problems", needed: "Moderate", shown: "Moderate", met: true, quotes: ["Hypertension, stable", "continue metoprolol 25 mg twice daily"] },
  { element: "data", needed: "Moderate", shown: "Straightforward", met: false, quotes: [] },
  { element: "risk", needed: "Moderate", shown: "Low", met: false, quotes: ["continue metoprolol 25 mg twice daily"] },
  { element: "time", needed: 30, shown: null, met: false, quotes: [] },
];

const UPCODED = finding({
  kind: "em",
  key: "em",
  action: "lower",
  code_before: "99309",
  code_after: "99308",
  reasoning: "Billed 99309; the note supports 99308 because the verified decision making is Low.",
  detail: {
    verdict: "upcoded",
    levels: ROWS,
    gaps: [
      { elements: ["data"], needs: ["three unique tests"] },
      { elements: ["risk"], needs: ["prescription drug management", "its effect assessed"] },
      { elements: ["time"], needs: ["a total time of 30 minutes or more on the date of service"] },
    ],
    evidence_items: [
      { element: "risk", kind: "prescription_drug", label: "metoprolol", quotes: [], level: "Low", counted: true, why: "no_effect_assessed" },
      { element: "data", kind: "external_note", label: "Nursing notes", quotes: [], level: null, counted: false, why: "internal_record" },
      { element: "problems", kind: "stable_chronic", label: "Hypertension", quotes: [], level: "Moderate", counted: true, why: null },
    ],
    unverified: [{ element: "data", item: "CBC", field: "quote", quote: "CBC reviewed, normal" }],
    raise_blocked: null,
    raise_target: null,
    raise_capped: false,
    model_code: "99309",
    rail: "mdm",
  },
});

const DOWNCODED = finding({
  kind: "em",
  key: "em",
  action: "raise",
  code_before: "99308",
  code_after: "99309",
  reasoning: "Billed 99308; the note supports 99309 because problems and risk are Moderate.",
  detail: { verdict: "downcoded", levels: ROWS, gaps: [], evidence_items: [], unverified: [], raise_target: "99310", raise_blocked: null, raise_capped: true },
});

const READ = { analysis: { status: "succeeded", cdi: { overallCDIScore: 80 } } as never };

describe("visitLevel", () => {
  it("reads the rows, gaps, items not counted in full and quotes not found", () => {
    const level = visitLevel(UPCODED);
    expect(level?.verdict).toBe("upcoded");
    expect(level?.rows.map((row) => [row.element, row.needed, row.shown, row.met])).toEqual([
      ["problems", "Moderate", "Moderate", true],
      ["data", "Moderate", "Straightforward", false],
      ["risk", "Moderate", "Low", false],
      ["time", 30, null, false],
    ]);
    expect(level?.gaps).toHaveLength(3);
    expect(level?.notCounted).toEqual([
      { label: "metoprolol", reason: "no_effect_assessed" },
      { label: "Nursing notes", reason: "internal_record" },
    ]);
    expect(level?.dropped).toEqual([{ item: "CBC", quote: "CBC reviewed, normal" }]);
    expect(level?.blocked).toBeNull();
  });

  it("has no card for a reading stored before the visit-level table, or for another finding", () => {
    expect(visitLevel(finding({ kind: "em", key: "em", action: "lower", detail: { mdm_level: "Low" } }))).toBeNull();
    expect(visitLevel(finding({ detail: { levels: ROWS } }))).toBeNull();
  });

  it("reads which check lowered Bodha's reading of the note, and nothing when none did", () => {
    expect(visitLevel(UPCODED)?.rail).toEqual({ code: "99309", kind: "mdm" });
    expect(visitLevel(DOWNCODED)?.rail).toBeNull();
    expect(visitLevel({ ...UPCODED, detail: { ...UPCODED.detail, rail: "guess" } })?.rail).toBeNull();
    expect(visitLevel({ ...UPCODED, detail: { ...UPCODED.detail, model_code: null } })?.rail).toBeNull();
  });

  it("keeps what follows because in the reasoning", () => {
    expect(supportedBecause("Billed 99308; the note supports 99309 because risk is Moderate.")).toBe("risk is Moderate.");
    expect(supportedBecause("Risk is Moderate.")).toBe("Risk is Moderate.");
  });
});

describe("the visit-level card", () => {
  it("shows an upcoded visit with what the billed code needs and what the note shows", () => {
    render(<SummaryPanel detail={noteDetail([UPCODED], READ)} />);
    expect(screen.getByRole("heading", { name: "Billed 99309, the note supports 99308" })).toBeInTheDocument();
    expect(screen.getByText("Billed higher")).toBeInTheDocument();
    const table = screen.getByRole("table", { name: "What the billed level needs and what the note shows" });
    const risk = within(table).getByRole("row", { name: /Risk/ });
    expect(within(risk).getByText("Low")).toBeInTheDocument();
    expect(within(risk).getByText("Short")).toBeInTheDocument();
    expect(within(table).getByRole("row", { name: /Time/ })).toHaveTextContent("30 min");
    expect(screen.getByText("To support 99309 the note needs one of:")).toBeInTheDocument();
    expect(screen.getByText("prescription drug management and its effect assessed")).toBeInTheDocument();
    expect(screen.getByText("Not found in the note")).toBeInTheDocument();
    expect(screen.getByText("CBC: “CBC reviewed, normal”")).toBeInTheDocument();
    expect(screen.getByText("metoprolol: no effect assessed, so low risk")).toBeInTheDocument();
    expect(screen.getByText("Nursing notes: the facility's own record, not an outside note")).toBeInTheDocument();
    expect(screen.queryByText(/the verified decision making is Low/)).not.toBeInTheDocument();
    expect(screen.getByText("Bodha's reading of the note gave 99309, above what the verified decision making supports")).toBeInTheDocument();
  });

  it("says when the billed-code review or the documented time lowered Bodha's reading", () => {
    const reviewed = visitLevel({ ...UPCODED, detail: { ...UPCODED.detail, model_code: "99310", rail: "code_review" } });
    const timed = visitLevel({ ...UPCODED, detail: { ...UPCODED.detail, rail: "time" } });
    if (!reviewed || !timed) throw new Error("no level");
    const { unmount } = render(<VisitLevelCard level={reviewed} em={UPCODED} />);
    expect(screen.getByText("Bodha's reading of the note gave 99310; the billed-code review lowered it")).toBeInTheDocument();
    unmount();
    render(<VisitLevelCard level={timed} em={UPCODED} />);
    expect(screen.getByText("Bodha's reading of the note gave 99309, above what the verified total time supports")).toBeInTheDocument();
  });

  it("explains a downcoded visit and the higher code it does not suggest", () => {
    const level = visitLevel(DOWNCODED);
    if (!level) throw new Error("no level");
    render(<VisitLevelCard level={level} em={DOWNCODED} />);
    expect(screen.getByText("Billed lower")).toBeInTheDocument();
    expect(screen.getByText("The note supports 99309 because problems and risk are Moderate.")).toBeInTheDocument();
    expect(screen.getByText("99310 is not suggested: it is more than one level above the billed code")).toBeInTheDocument();
  });

  it("highlights a quote in the note when it is chosen", async () => {
    const focus = vi.fn();
    const level = visitLevel(UPCODED);
    if (!level) throw new Error("no level");
    const user = userEvent.setup();
    render(
      <QuoteFocusContext value={{ focused: null, focus }}>
        <VisitLevelCard level={level} em={UPCODED} />
      </QuoteFocusContext>,
    );

    await user.click(screen.getByRole("button", { name: "Show in the note: “Hypertension, stable”" }));

    expect(focus).toHaveBeenCalledWith("Hypertension, stable");
  });
});
