import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { StatCell, StatGrid } from "../StatGrid";

describe("StatCell", () => {
  it("shows a figure as plain text when it has no destination", () => {
    render(
      <StatGrid label="Summary">
        <StatCell label="Median time" value="4 min" />
        <StatCell label="People" value="12" href={null} />
      </StatGrid>,
    );
    const grid = screen.getByRole("region", { name: "Summary" });
    expect(within(grid).queryAllByRole("link")).toEqual([]);
    expect(within(grid).getByText("4 min")).toBeInTheDocument();
    expect(within(grid).getByText("People").parentElement).toHaveTextContent(/^People, 12$/);
  });

  it("opens its records as a real link named by the label and the figure", () => {
    render(
      <StatGrid label="Summary">
        <StatCell label="Organizations" value="3" href="/hq/organizations" />
      </StatGrid>,
    );
    const link = screen.getByRole("link", { name: "Organizations, 3" });
    expect(link.tagName).toBe("A");
    expect(link).toHaveAttribute("href", "/hq/organizations");
  });

  it("reads the note after the figure, so the name holds every word the cell shows", () => {
    render(
      <StatGrid label="Summary">
        <StatCell label="Waiting" value="12" note="3 reading now" href="/queue" />
      </StatGrid>,
    );
    expect(screen.getByRole("link", { name: "Waiting, 12, 3 reading now" })).toHaveAttribute("href", "/queue");
  });

  it("is reached with the keyboard, skipping the cells that are plain text", async () => {
    const events = userEvent.setup();
    render(
      <StatGrid label="Summary">
        <StatCell label="Median time" value="4 min" />
        <StatCell label="Practices" value="8" href="/hq/practices?status=live" />
      </StatGrid>,
    );
    await events.tab();
    expect(screen.getByRole("link", { name: "Practices, 8" })).toHaveFocus();
    await events.tab();
    expect(document.body).toHaveFocus();
  });

  it("draws a lane dot beside the label and the larger figure in a large grid", () => {
    render(
      <StatGrid label="Waiting for review" size="lg">
        <StatCell label="Needs a coder" value="4" tone="warn" href="/queue?lane=coder" />
      </StatGrid>,
    );
    const link = screen.getByRole("link", { name: "Needs a coder, 4" });
    const dot = within(link).getByText("Needs a coder").parentElement?.querySelector("[aria-hidden='true']");
    expect(dot).not.toBeNull();
    expect(dot).toBeEmptyDOMElement();
    expect(link).toHaveAttribute("href", "/queue?lane=coder");
  });

  it("keeps a labelled dot's words in their own part beside the dot, read before the figure", () => {
    render(
      <StatGrid label="Checks">
        <StatCell label="Billed lower samples to check" value="0" tone="warn" />
      </StatGrid>,
    );
    const words = screen.getByText("Billed lower samples to check");
    expect(words.parentElement?.querySelector("[aria-hidden='true']")).not.toBeNull();
    expect(words.parentElement?.lastElementChild).toBe(words);
    expect(screen.getByRole("region", { name: "Checks" })).toHaveTextContent(/^Billed lower samples to check, 0$/);
  });
});
