import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { BackLink } from "../BackLink";

describe("BackLink", () => {
  it("is a quiet link named by the page it goes back to, not a button", () => {
    render(<BackLink href="/training">Training</BackLink>);
    const link = screen.getByRole("link", { name: "Training" });
    expect(link).toHaveAttribute("href", "/training");
    expect(link).toHaveClass("text-secondary");
    expect(link).not.toHaveClass("bg-fill");
  });
});
