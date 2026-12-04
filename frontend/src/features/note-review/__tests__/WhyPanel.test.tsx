import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { WhyPanel } from "../components/WhyPanel";
import { findingWhy } from "../findingWhy";
import { QuoteFocusContext } from "../quoteFocus";
import { finding } from "./fixtures";

const WHY = {
  rules: [
    {
      id: "icd.specificity",
      title: "Code to the highest level of detail",
      source: "ICD-10-CM Official Guidelines for Coding and Reporting",
      section: "Section I.B.2",
      url: "https://www.cms.gov/medicare/coding-billing/icd-10-codes",
    },
    { id: "practice.listed", title: "A code the practice lists for checking", source: "Setup", section: "Common codes", url: "" },
  ],
  quotes: ["A1c 8.4"],
  alternatives: [{ code: "E11.9", why: "The note documents E11.65, not E11.9." }],
  would_change: ["Document the CKD stage."],
};

const REPLACED = finding({ kind: "diagnosis", key: "dx:E11.9", action: "replace", code_before: "E11.9", code_after: "E11.65", detail: { why: WHY } });

describe("findingWhy", () => {
  it("reads the rules, quotes, alternatives and what would change the code", () => {
    const why = findingWhy(REPLACED);
    expect(why?.rules.map((rule) => [rule.id, rule.url])).toEqual([
      ["icd.specificity", "https://www.cms.gov/medicare/coding-billing/icd-10-codes"],
      ["practice.listed", null],
    ]);
    expect(why?.alternatives).toEqual([{ code: "E11.9", why: "The note documents E11.65, not E11.9." }]);
    expect(why?.wouldChange).toEqual(["Document the CKD stage."]);
  });

  it("has nothing to show for a finding without a why", () => {
    expect(findingWhy(finding({ detail: {} }))).toBeNull();
    expect(findingWhy(finding({ detail: { why: { rules: [], quotes: [] } } }))).toBeNull();
  });
});

describe("WhyPanel", () => {
  it("is folded until opened, then shows the rule with its source and what was considered", async () => {
    const user = userEvent.setup();
    render(<WhyPanel finding={REPLACED} />);
    const toggle = screen.getByRole("button", { name: "Why" });
    expect(toggle).toHaveAttribute("aria-expanded", "false");
    expect(screen.queryByText("Code to the highest level of detail")).not.toBeInTheDocument();

    await user.click(toggle);

    expect(toggle).toHaveAttribute("aria-expanded", "true");
    expect(screen.getByText("Code to the highest level of detail")).toBeInTheDocument();
    const source = screen.getByRole("link", { name: "ICD-10-CM Official Guidelines for Coding and Reporting · Section I.B.2" });
    expect(source).toHaveAttribute("href", "https://www.cms.gov/medicare/coding-billing/icd-10-codes");
    expect(source).toHaveAttribute("target", "_blank");
    expect(screen.getByText("Setup · Common codes")).toBeInTheDocument();
    expect(screen.getByText("E11.9: The note documents E11.65, not E11.9.")).toBeInTheDocument();
    expect(screen.getByText("Document the CKD stage.")).toBeInTheDocument();
  });

  it("focuses a quote in the note", async () => {
    const focus = vi.fn();
    const user = userEvent.setup();
    render(
      <QuoteFocusContext value={{ focused: null, focus }}>
        <WhyPanel finding={REPLACED} />
      </QuoteFocusContext>,
    );

    await user.click(screen.getByRole("button", { name: "Why" }));
    await user.click(screen.getByRole("button", { name: "Show in the note: “A1c 8.4”" }));

    expect(focus).toHaveBeenCalledWith("A1c 8.4");
  });

  it("shows nothing for a finding without a why", () => {
    const { container } = render(<WhyPanel finding={finding({ detail: {} })} />);
    expect(container).toBeEmptyDOMElement();
  });
});
