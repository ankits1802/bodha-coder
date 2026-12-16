import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { Toggle } from "../Toggle";

describe("Toggle", () => {
  it("draws an off switch's track in the outline colour, which keeps 3:1 against the surface, not the hairline separator", () => {
    render(<Toggle label="Daily summary" checked={false} onChange={vi.fn()} />);
    const track = screen.getByRole("switch", { name: "Daily summary" });
    expect(track).toHaveClass("bg-outline");
    expect(track).not.toHaveClass("bg-separator");
  });
});
