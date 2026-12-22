import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { PaneSlot, PaneSwitch } from "../components/PaneSwitch";
import { QuoteButton } from "../components/QuoteButton";
import { QuoteFocusContext, useFocusedQuote } from "../quoteFocus";
import { useReviewPane } from "../useReviewPane";

const QUOTE = "Left heel ulcer";

function Harness() {
  const quotes = useFocusedQuote();
  const panes = useReviewPane(quotes.api);
  return (
    <QuoteFocusContext value={panes.quotes}>
      <PaneSwitch panes={panes} />
      <PaneSlot pane="note" shown={panes.pane}>
        <p>{quotes.focused?.quote ?? "No quote"}</p>
      </PaneSlot>
      <PaneSlot pane="findings" shown={panes.pane}>
        <QuoteButton quote={QUOTE} />
      </PaneSlot>
    </QuoteFocusContext>
  );
}

function screenWide(wide: boolean): void {
  vi.stubGlobal("matchMedia", (query: string) => ({ matches: wide && query === "(min-width: 64rem)", media: query }));
}

function shown(): string | null {
  return screen.getByRole("radio", { checked: true }).textContent;
}

describe("the note and the findings, one at a time on a phone", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    document.documentElement.scrollTop = 0;
  });

  it("starts on the findings and keeps the other pane out of sight below the large breakpoint only", async () => {
    screenWide(false);
    const user = userEvent.setup();
    render(<Harness />);
    expect(shown()).toBe("Findings");
    expect(screen.getByText("No quote").parentElement).toHaveClass("max-lg:hidden");
    await user.click(screen.getByRole("radio", { name: "Note" }));
    expect(screen.getByText("No quote").parentElement).not.toHaveClass("max-lg:hidden");
    expect(screen.queryByRole("button", { name: "Back to Finding" })).not.toBeInTheDocument();
  });

  it("opens the note at a quote, and goes back to the same place in the findings", async () => {
    screenWide(false);
    const user = userEvent.setup();
    render(<Harness />);
    document.documentElement.scrollTop = 640;
    const quote = screen.getByRole("button", { name: new RegExp(QUOTE) });
    await user.click(quote);
    expect(shown()).toBe("Note");
    expect(screen.getByText(QUOTE, { selector: "p" })).toBeInTheDocument();
    document.documentElement.scrollTop = 90;
    await user.click(screen.getByRole("button", { name: "Back to Finding" }));
    expect(shown()).toBe("Findings");
    expect(document.documentElement.scrollTop).toBe(640);
    expect(quote).toHaveFocus();
  });

  it("remembers how far each pane was read", async () => {
    screenWide(false);
    const user = userEvent.setup();
    render(<Harness />);
    document.documentElement.scrollTop = 300;
    await user.click(screen.getByRole("radio", { name: "Note" }));
    expect(document.documentElement.scrollTop).toBe(0);
    await user.click(screen.getByRole("radio", { name: "Findings" }));
    expect(document.documentElement.scrollTop).toBe(300);
  });

  it("switches nothing where both panes are in view", async () => {
    screenWide(true);
    const user = userEvent.setup();
    render(<Harness />);
    await user.click(screen.getByRole("button", { name: new RegExp(QUOTE) }));
    expect(shown()).toBe("Findings");
    expect(screen.getByText(QUOTE, { selector: "p" })).toBeInTheDocument();
  });
});
