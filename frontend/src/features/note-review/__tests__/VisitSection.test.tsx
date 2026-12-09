import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { VisitSection } from "../components/DetailSections";
import { OverviewHero } from "../components/OverviewHero";
import { VisitLevelNotes } from "../components/VisitLevelNotes";
import { VisitLevelRows } from "../components/VisitLevelRows";
import { QuoteFocusContext } from "../quoteFocus";
import { visitLevel } from "../visitLevel";
import { DOWNCODED, UPCODED } from "./visitFixtures";

function Card({ em }: { em: typeof UPCODED }) {
  const level = visitLevel(em);
  if (!level) throw new Error("no level");
  return (
    <>
      <VisitLevelRows rows={level.rows} />
      <VisitLevelNotes level={level} em={em} />
    </>
  );
}

describe("the visit level", () => {
  it("leads with the suggested code, strikes the billed one and folds what the billed code needs under Visit level", async () => {
    const user = userEvent.setup();
    render(
      <>
        <OverviewHero em={UPCODED} ladder={null} />
        <VisitSection em={UPCODED} />
      </>,
    );
    expect(screen.getByText("99308")).toBeInTheDocument();
    expect(screen.getByText("99309", { selector: "s" })).toBeInTheDocument();
    expect(screen.getAllByText("Billed higher")).toHaveLength(2);
    const toggle = screen.getByRole("button", { name: /^Visit level/ });
    expect(toggle).toHaveAttribute("aria-expanded", "false");
    expect(screen.queryByRole("table")).not.toBeInTheDocument();
    await user.click(toggle);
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
    const { unmount } = render(<Card em={{ ...UPCODED, detail: { ...UPCODED.detail, model_code: "99310", rail: "code_review" } }} />);
    expect(screen.getByText("Bodha's reading of the note gave 99310; the billed-code review lowered it")).toBeInTheDocument();
    unmount();
    render(<Card em={{ ...UPCODED, detail: { ...UPCODED.detail, rail: "time" } }} />);
    expect(screen.getByText("Bodha's reading of the note gave 99309, above what the verified total time supports")).toBeInTheDocument();
  });

  it("explains a visit billed lower and the higher code it does not suggest", () => {
    render(
      <>
        <OverviewHero em={DOWNCODED} ladder={null} />
        <Card em={DOWNCODED} />
      </>,
    );
    expect(screen.getByText("Billed lower")).toBeInTheDocument();
    expect(screen.getByText("The note supports 99309 because problems and risk are Moderate.")).toBeInTheDocument();
    expect(screen.getByText("99310 is not suggested: it is more than one level above the billed code")).toBeInTheDocument();
  });

  it("highlights a quote in the note when it is chosen", async () => {
    const focus = vi.fn();
    const user = userEvent.setup();
    render(
      <QuoteFocusContext value={{ focused: null, focus }}>
        <Card em={UPCODED} />
      </QuoteFocusContext>,
    );

    await user.click(screen.getByRole("button", { name: "Show in the note: “Hypertension, stable”" }));

    expect(focus).toHaveBeenCalledWith("Hypertension, stable");
  });
});
