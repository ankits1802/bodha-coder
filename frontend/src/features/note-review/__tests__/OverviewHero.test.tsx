import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { VisitLadder } from "@/lib/api/types";
import { meterText } from "../components/LevelMeters";
import { LevelScale } from "../components/LevelScale";
import { OverviewHero } from "../components/OverviewHero";
import { finding } from "./fixtures";

const NURSING: VisitLadder = {
  family: "Nursing facility, subsequent",
  levels: [
    { code: "99307", mdm: "Straightforward" },
    { code: "99308", mdm: "Low" },
    { code: "99309", mdm: "Moderate" },
    { code: "99310", mdm: "High" },
  ],
  mdm_steps: ["Straightforward", "Low", "Moderate", "High"],
};

const ROWS = [
  { element: "problems", needed: "Moderate", shown: "Moderate", met: true, quotes: [] },
  { element: "data", needed: "Moderate", shown: "Straightforward", met: false, quotes: [] },
  { element: "risk", needed: "Moderate", shown: null, met: false, quotes: [] },
  { element: "time", needed: 30, shown: null, met: false, quotes: [] },
];

const LOWERED = finding({
  kind: "em",
  key: "em",
  action: "lower",
  code_before: "99309",
  code_after: "99308",
  amount_change: -40.42,
  detail: { verdict: "upcoded", levels: ROWS, mdm_level: "Low" },
});
const KEPT = finding({ kind: "em", key: "em", action: "keep", code_before: "99308", code_after: "99308", detail: { verdict: "supported", levels: ROWS } });
const UNCONFIRMED = finding({ kind: "em", key: "em", action: "review", code_before: "99309", code_after: null, title: "Visit level could not be confirmed" });

function rung(code: string): HTMLElement {
  const ladder = screen.getByRole("list", { name: "Levels of Nursing facility, subsequent" });
  return within(ladder).getByText(code).closest("li") as HTMLElement;
}

describe("the overview's visit level", () => {
  it("leads with the suggested code, the code the provider billed beside it and the estimated difference", () => {
    render(<OverviewHero em={LOWERED} />);
    expect(screen.getByText("Suggested Code")).toBeInTheDocument();
    expect(screen.getByText("99308", { selector: "p" })).toBeInTheDocument();
    expect(screen.getByText("Coded by Provider")).toBeInTheDocument();
    expect(screen.getByText("99309", { selector: "p" })).toBeInTheDocument();
    expect(screen.queryByText("99309", { selector: "s" })).not.toBeInTheDocument();
    expect(screen.getByText("-$40.42 est.")).toBeInTheDocument();
    expect(screen.getByText("Billed higher")).toBeInTheDocument();
    expect(screen.getByText("· Low decision making")).toBeInTheDocument();
  });

  it("says under the provider's code whether it came from the upload or was read from the note", () => {
    const { rerender } = render(<OverviewHero em={LOWERED} source="note" />);
    expect(screen.getByText("Read from the note")).toBeInTheDocument();
    rerender(<OverviewHero em={LOWERED} source="upload" />);
    expect(screen.getByText("From the upload")).toBeInTheDocument();
    rerender(<OverviewHero em={LOWERED} source={null} />);
    expect(screen.queryByText(/From the upload|Read from the note/)).not.toBeInTheDocument();
  });

  it("names a visit with no billed visit code as such", () => {
    const added = finding({ kind: "em", key: "em", action: "add", code_before: null, code_after: "99214" });
    render(<OverviewHero em={added} source="none" />);
    expect(screen.getByText("No billed visit code")).toBeInTheDocument();
    expect(screen.queryByText("Coded by Provider")).not.toBeInTheDocument();
  });

  it("marks the billed and the suggested level on the family's ladder", () => {
    render(<LevelScale em={LOWERED} ladder={NURSING} />);
    expect(rung("99307")).toHaveTextContent(/^99307$/);
    expect(rung("99308")).toHaveTextContent("99308Suggested");
    expect(rung("99309")).toHaveTextContent("99309Coded by provider");
    expect(rung("99310")).toHaveTextContent(/^99310$/);
  });

  it("names one level both billed and suggested when the level is correct", () => {
    render(
      <>
        <OverviewHero em={KEPT} />
        <LevelScale em={KEPT} ladder={NURSING} />
      </>,
    );
    expect(screen.getByText("Level correct")).toBeInTheDocument();
    expect(rung("99308")).toHaveTextContent("99308Coded by provider and suggested");
  });

  it("shows the billed code, not a suggestion, when the level could not be confirmed", () => {
    render(
      <>
        <OverviewHero em={UNCONFIRMED} />
        <LevelScale em={UNCONFIRMED} ladder={NURSING} />
      </>,
    );
    expect(screen.getByText("Billed Code")).toBeInTheDocument();
    expect(screen.queryByText("Suggested Code")).not.toBeInTheDocument();
    expect(screen.queryByText("Coded by Provider")).not.toBeInTheDocument();
    expect(screen.getByText("Could not confirm")).toBeInTheDocument();
    expect(rung("99309")).toHaveTextContent("99309Coded by provider");
    expect(screen.queryByText("Suggested")).not.toBeInTheDocument();
  });

  it("names each meter by the practice's decision-making table and says what the note shows against what the billed level needs", () => {
    render(<LevelScale em={LOWERED} ladder={NURSING} />);
    expect(screen.getByText("Number and Complexity of Problems Addressed")).toBeInTheDocument();
    expect(screen.getByText("Amount and/or Complexity of Data to be Reviewed and Analyzed")).toBeInTheDocument();
    expect(screen.getByText("Risk of Complications and/or Morbidity or Mortality of Patient Management")).toBeInTheDocument();
    expect(screen.getByText("Moderate · met")).toBeInTheDocument();
    expect(screen.getByText("Straightforward · needs Moderate")).toBeInTheDocument();
    expect(screen.getByText("None · needs Moderate")).toBeInTheDocument();
    expect(screen.queryByText("Time")).not.toBeInTheDocument();
    expect(meterText({ shown: "Low", needed: null, met: null })).toBe("Low");
  });

  it("marks the step the billed level needs as the target only while the note falls short of it", () => {
    const { container } = render(<LevelScale em={LOWERED} ladder={NURSING} />);
    const meters = [...container.querySelectorAll("dl > div")].map((meter) =>
      [...meter.querySelectorAll("[data-step]")].map((step) => step.getAttribute("data-step")),
    );
    expect(meters).toEqual([
      ["filled", "filled", "filled", "empty"],
      ["filled", "empty", "needed", "empty"],
      ["empty", "empty", "needed", "empty"],
    ]);
  });

  it("keeps the hero free of the ladder and the meters, which follow the reasons", () => {
    render(<OverviewHero em={LOWERED} />);
    expect(screen.queryByRole("list")).not.toBeInTheDocument();
    expect(screen.queryByText("Straightforward · needs Moderate")).not.toBeInTheDocument();
  });
});
