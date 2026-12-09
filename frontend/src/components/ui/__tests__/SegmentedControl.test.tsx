import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { SegmentedControl } from "../SegmentedControl";

const SEGMENTS = [
  { value: "week", label: "Week" },
  { value: "month", label: "Month" },
];

describe("SegmentedControl", () => {
  it("lets Tab reach the chosen segment only", () => {
    render(<SegmentedControl label="Range" value="month" segments={SEGMENTS} onChange={() => undefined} />);
    expect(screen.getByRole("radio", { name: "Month" })).toHaveAttribute("tabindex", "0");
    expect(screen.getByRole("radio", { name: "Week" })).toHaveAttribute("tabindex", "-1");
  });

  it("checks nothing when no segment is chosen and still lets Tab reach the first", () => {
    render(<SegmentedControl label="Range" value={null} segments={SEGMENTS} onChange={() => undefined} />);
    expect(screen.getAllByRole("radio").map((radio) => radio.getAttribute("aria-checked"))).toEqual(["false", "false"]);
    expect(screen.getByRole("radio", { name: "Week" })).toHaveAttribute("tabindex", "0");
  });

  it("keeps a space between a segment's label and its count in the radio's name", () => {
    render(<SegmentedControl label="Practices" value="live" segments={[{ value: "live", label: "Live", count: 12 }, { value: "trial", label: "Trial", count: 3 }]} onChange={() => undefined} />);
    expect(screen.getByRole("radio", { name: "Live 12" })).toHaveAttribute("aria-checked", "true");
    expect(screen.getByRole("radio", { name: "Trial 3" })).toHaveAttribute("aria-checked", "false");
  });

  it("draws a pill with an icon beside each label and keeps the radio names to the words", () => {
    const segments = SEGMENTS.map((segment) => ({ ...segment, icon: <svg aria-hidden="true" data-testid={`icon-${segment.value}`} /> }));
    render(<SegmentedControl label="Range" value="week" segments={segments} variant="pill" onChange={() => undefined} />);
    const week = screen.getByRole("radio", { name: "Week" });
    expect(week).toHaveAttribute("aria-checked", "true");
    expect(week).toContainElement(screen.getByTestId("icon-week"));
    expect(week.className).toContain("bg-inverse");
    expect(screen.getByRole("radio", { name: "Month" }).className).not.toContain("bg-inverse");
  });
});
