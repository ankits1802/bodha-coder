import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { FoldButton, FoldIconButton } from "../FoldButton";

describe("FoldButton", () => {
  it("is one button named by its facts, with the chevron last and outside the part that wraps", async () => {
    const onToggle = vi.fn();
    const user = userEvent.setup();
    render(
      <FoldButton open={false} controls="list" onToggle={onToggle}>
        <span>Elena Varga</span>
        <span>3 flagged</span>
      </FoldButton>,
    );
    const button = screen.getByRole("button", { name: "Elena Varga 3 flagged" });
    expect(button).toHaveAttribute("aria-expanded", "false");
    expect(button).toHaveAttribute("aria-controls", "list");
    const facts = screen.getByText("3 flagged").parentElement;
    expect(facts).toBe(screen.getByText("Elena Varga").parentElement);
    expect(button.lastElementChild?.tagName.toLowerCase()).toBe("svg");
    await user.click(button);
    expect(onToggle).toHaveBeenCalledOnce();
  });
});

describe("FoldIconButton", () => {
  it("is named by its label and says whether it is open", async () => {
    const onToggle = vi.fn();
    const user = userEvent.setup();
    render(<FoldIconButton open label="Providers of Lakeside" onToggle={onToggle} />);
    const button = screen.getByRole("button", { name: "Providers of Lakeside" });
    expect(button).toHaveAttribute("aria-expanded", "true");
    await user.click(button);
    expect(onToggle).toHaveBeenCalledOnce();
  });
});
