import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { UnplacedQuotes } from "../UnplacedQuotes";

const QUOTES = ["Knee pain on both sides", "Left knee swelling", "Uses a cane", "Walks with a limp", "Ice twice daily"];

describe("UnplacedQuotes", () => {
  it("lists the first three quotes and folds the rest behind Show all, so the pages stay near the top", async () => {
    const onQuote = vi.fn();
    const user = userEvent.setup();
    render(<UnplacedQuotes quotes={QUOTES} partial={0} onQuote={onQuote} />);
    const region = screen.getByRole("region", { name: "5 quotes could not be placed on the PDF" });
    expect(within(region).getAllByRole("listitem")).toHaveLength(3);
    const toggle = within(region).getByRole("button", { name: "Show all 5" });
    expect(toggle).toHaveAttribute("aria-expanded", "false");

    await user.click(toggle);

    expect(within(region).getAllByRole("listitem")).toHaveLength(5);
    expect(within(region).getByRole("button", { name: "Show fewer" })).toHaveAttribute("aria-expanded", "true");
    await user.click(within(region).getByRole("button", { name: "Ice twice daily" }));
    expect(onQuote).toHaveBeenCalledWith("Ice twice daily");
  });

  it("lists three or fewer quotes without a toggle", () => {
    render(<UnplacedQuotes quotes={QUOTES.slice(0, 3)} partial={0} onQuote={vi.fn()} />);
    expect(screen.getAllByRole("listitem")).toHaveLength(3);
    expect(screen.queryByRole("button", { name: /^Show / })).not.toBeInTheDocument();
  });

  it("says how many more were placed in part", () => {
    const { rerender } = render(<UnplacedQuotes quotes={QUOTES.slice(0, 2)} partial={3} onQuote={vi.fn()} />);
    expect(screen.getByRole("region", { name: "2 quotes could not be placed on the PDF and 3 were placed in part" })).toBeInTheDocument();

    rerender(<UnplacedQuotes quotes={QUOTES.slice(0, 1)} partial={1} onQuote={vi.fn()} />);
    expect(screen.getByRole("region", { name: "1 quote could not be placed on the PDF and 1 was placed in part" })).toBeInTheDocument();
  });

  it("shows nothing when every quote was placed, whole or in part", () => {
    const { container } = render(<UnplacedQuotes quotes={[]} partial={2} onQuote={vi.fn()} />);
    expect(container).toBeEmptyDOMElement();
  });
});
