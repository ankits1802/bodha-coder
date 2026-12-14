import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { FindingRow } from "../components/FindingRow";
import { VisitWhy } from "../components/VisitWhy";
import { UPCODED } from "./visitFixtures";

const TABLES = {
  problems: /^Number and Complexity of Problems Addressed/,
  data: /^Amount and\/or Complexity of Data to be Reviewed and Analyzed/,
  risk: /^Risk of Complications and\/or Morbidity or Mortality of Patient Management/,
};

function row(name: RegExp): HTMLElement {
  return screen.getByRole("button", { name });
}

describe("why the visit level, said once", () => {
  it("reads each table's verdict against the billed level", () => {
    render(<VisitWhy em={UPCODED} />);
    expect(row(TABLES.problems)).toHaveTextContent("Required component present against 99309");
    expect(row(TABLES.data)).toHaveTextContent("Required component absent against 99309");
  });

  it("keeps the reasoning's summary and leaves each table's level and items to its row, never dropping a fact", () => {
    const reasoning =
      "Billed 99309; the note supports 99308 because the verified decision making is Low (2 of 3 elements). " +
      "Number and Complexity of Problems Addressed: Moderate (Hypertension). " +
      "Amount and/or Complexity of Data to be Reviewed and Analyzed: Straightforward (nothing counted). " +
      "Risk of Complications and/or Morbidity or Mortality of Patient Management: Low (metoprolol).";
    const mdm = {
      problems: { level: "Moderate", reason: "Hypertension" },
      data: { level: "Straightforward", reason: "" },
      risk: { level: "Low", reason: "metoprolol" },
    };
    render(<VisitWhy em={{ ...UPCODED, reasoning, detail: { ...UPCODED.detail, mdm_elements: mdm } }} />);
    expect(screen.getByText("Billed 99309; the note supports 99308 because the verified decision making is Low (2 of 3 elements).")).toBeInTheDocument();
    expect(screen.queryByText(new RegExp("Problems Addressed: Moderate"))).not.toBeInTheDocument();
    expect(row(TABLES.problems)).toHaveTextContent("Hypertension");
    expect(row(TABLES.problems)).toHaveTextContent("Moderate");
    expect(row(TABLES.risk)).toHaveTextContent("metoprolol");
    expect(row(TABLES.data)).toHaveTextContent("Straightforward");
  });

  it("keeps the whole reasoning when it does not hold a part for every table", () => {
    const reasoning = "Billed 99309; the note supports 99308. Number and Complexity of Problems Addressed: Moderate (Hypertension).";
    render(<VisitWhy em={{ ...UPCODED, reasoning }} />);
    expect(screen.getByText(reasoning)).toBeInTheDocument();
  });
});

describe("the visit row in Changes", () => {
  it("leaves the reasoning, the decision-making grid and the rules to Why right above it", () => {
    const { unmount } = render(
      <ul>
        <FindingRow finding={UPCODED} whyAbove />
      </ul>,
    );
    expect(screen.queryByText(UPCODED.reasoning ?? "")).not.toBeInTheDocument();
    unmount();
    render(
      <ul>
        <FindingRow finding={UPCODED} />
      </ul>,
    );
    expect(screen.getByText(UPCODED.reasoning ?? "")).toBeInTheDocument();
  });
});
