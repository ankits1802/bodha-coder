import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { LevelLadder, ladderSpan } from "../LevelLadder";

const CODES = ["99307", "99308", "99309", "99310"];
const NAMES = { suggested: "Suggested", billed: "Billed", both: "Billed and suggested" };

function steps(): string[] {
  return within(screen.getByRole("list", { name: "Levels of the family" }))
    .getAllByRole("listitem")
    .map((step) => step.textContent ?? "");
}

describe("the level ladder", () => {
  it("names every level of the family and marks the billed and the suggested code in words", () => {
    render(<LevelLadder label="Levels of the family" codes={CODES} billed="99309" suggested="99308" tone="bad" names={NAMES} />);
    expect(steps()).toEqual(["99307", "99308Suggested", "99309Billed", "99310"]);
  });

  it("names one level billed and suggested when the two are the same", () => {
    render(<LevelLadder label="Levels of the family" codes={CODES} billed="99308" suggested="99308" tone="ok" names={NAMES} />);
    expect(steps()).toEqual(["99307", "99308Billed and suggested", "99309", "99310"]);
  });

  it("writes the billed level in the tone it is given and the suggested one in ink", () => {
    render(<LevelLadder label="Levels of the family" codes={CODES} billed="99310" suggested="99309" tone="bad" names={{ ...NAMES, suggested: "Supported" }} />);
    expect(screen.getByText("Billed")).toHaveClass("text-bad-text");
    expect(screen.getByText("Supported")).toHaveClass("text-label");
  });

  it("writes a higher billed level in the warning tone", () => {
    render(<LevelLadder label="Levels of the family" codes={CODES} billed="99308" suggested="99309" tone="warn" names={NAMES} />);
    expect(screen.getByText("Billed")).toHaveClass("text-warn-text");
  });

  it("marks only the billed code when nothing is suggested", () => {
    render(<LevelLadder label="Levels of the family" codes={CODES} billed="99309" suggested={null} tone="neutral" names={NAMES} />);
    expect(steps()).toEqual(["99307", "99308", "99309Billed", "99310"]);
    expect(screen.queryByText("Suggested")).not.toBeInTheDocument();
  });

  it("joins the billed and suggested codes from the middle of one step to the middle of the other", () => {
    expect(ladderSpan(CODES, "99309", "99308")).toEqual({ left: "37.5%", width: "25%" });
    expect(ladderSpan(CODES, "99307", "99310")).toEqual({ left: "12.5%", width: "75%" });
    expect(ladderSpan(CODES, "99308", "99308")).toBeNull();
    expect(ladderSpan(CODES, "99214", "99308")).toBeNull();
  });
});
