import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { FindingEvidence } from "../components/FindingEvidence";
import { QuoteFocusContext } from "../quoteFocus";
import { finding } from "./fixtures";

const KEPT = finding({ kind: "diagnosis", key: "dx:I10", action: "keep", title: "Hypertension", evidence: ["BP 142/90", "Continue lisinopril"] });

describe("finding evidence", () => {
  it("lists the quotes that support a finding, tinted as in the note, and shows each one in the note", async () => {
    const focus = vi.fn();
    const user = userEvent.setup();
    render(
      <QuoteFocusContext value={{ focused: null, focus }}>
        <FindingEvidence finding={KEPT} />
      </QuoteFocusContext>,
    );

    const evidence = screen.getByRole("region", { name: "Evidence for Hypertension" });
    expect(within(evidence).getAllByRole("button")).toHaveLength(2);
    expect(evidence.querySelector("mark.hl-ok")).not.toBeNull();
    await user.click(within(evidence).getByRole("button", { name: "Show in the note: “BP 142/90”" }));
    expect(focus).toHaveBeenCalledWith("BP 142/90");
  });

  it("leaves the visit level to its own card and shows nothing without quotes", () => {
    const { container } = render(
      <>
        <FindingEvidence finding={finding({ kind: "em", action: "keep", evidence: ["Moderate risk"] })} />
        <FindingEvidence finding={finding({ kind: "diagnosis", action: "keep", evidence: [] })} />
      </>,
    );
    expect(container).toBeEmptyDOMElement();
  });
});
