import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { LinkRow } from "../LinkRow";

describe("LinkRow", () => {
  it("is one link named by its facts, with the chevron outside the part that wraps", () => {
    render(
      <LinkRow href="/notes/n-1">
        <span>Ines Marlowe</span>
        <span>Overdue</span>
      </LinkRow>,
    );
    const link = screen.getByRole("link", { name: /Ines Marlowe/ });
    expect(link).toHaveAttribute("href", "/notes/n-1");
    const chevron = link.querySelector("svg");
    const facts = screen.getByText("Overdue").parentElement;
    expect(link.lastElementChild).toBe(chevron);
    expect(chevron).toHaveAttribute("aria-hidden", "true");
    expect(facts).toBe(screen.getByText("Ines Marlowe").parentElement);
    expect(facts).not.toBe(link);
    expect(link).toHaveAccessibleName("Ines Marlowe Overdue");
  });
});
