import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { PdfMarkLayer } from "../PdfMarkLayer";
import type { MarkBox } from "../pdfMarks";

function box(overrides: Partial<MarkBox> = {}): MarkBox {
  return {
    key: "0-0",
    highlight: 0,
    first: true,
    part: false,
    text: "increase metformin",
    tone: "warn",
    focused: false,
    keys: ["dx:E11.65"],
    left: 0.25,
    top: 0.5,
    width: 0.375,
    height: 0.0625,
    ...overrides,
  };
}

function renderLayer(boxes: MarkBox[], onMark = vi.fn()) {
  const view = render(
    <div data-pdf-pages="">
      <PdfMarkLayer boxes={boxes} onMark={onMark} />
    </div>,
  );
  return { ...view, onMark, user: userEvent.setup() };
}

describe("PdfMarkLayer", () => {
  it("places each box by its share of the page and keeps the tone's underline style", () => {
    renderLayer([box()]);
    const mark = screen.getByRole("button", { name: "increase metformin" });
    expect(mark).toHaveStyle({ left: "25%", top: "50%", width: "37.5%", height: "6.25%" });
    expect(mark).toHaveClass("hl-warn");
    expect(mark).toHaveAttribute("tabindex", "0");
  });

  it("gives a highlight one keyboard stop and opens it beside whichever line was clicked, returning to the first", async () => {
    const { container, onMark, user } = renderLayer([box(), box({ key: "0-1", first: false, top: 0.5625 })]);
    const start = screen.getByRole("button", { name: "increase metformin" });
    expect(screen.getAllByRole("button")).toHaveLength(1);

    const second = container.querySelectorAll("span")[1];
    expect(second).toHaveAttribute("aria-hidden", "true");
    if (second) await user.click(second);
    expect(onMark).toHaveBeenLastCalledWith(["dx:E11.65"], second, start);

    await user.click(start);
    expect(onMark).toHaveBeenLastCalledWith(["dx:E11.65"], start);
  });

  it("opens with Enter and Space", async () => {
    const { onMark, user } = renderLayer([box()]);
    screen.getByRole("button", { name: "increase metformin" }).focus();
    await user.keyboard("{Enter}");
    await user.keyboard(" ");
    expect(onMark).toHaveBeenCalledTimes(2);
  });

  it("draws a part of a quote in its tone with a dashed line along the top, says so in its name and opens like the whole", async () => {
    const { onMark, user } = renderLayer([box({ part: true })]);
    const mark = screen.getByRole("button", { name: "increase metformin, part of the quote" });
    expect(mark).toHaveClass("hl-warn", "[border-top:1.5px_dashed_var(--color-warn)]");

    await user.click(mark);

    expect(onMark).toHaveBeenLastCalledWith(["dx:E11.65"], mark);
  });

  it("draws a whole quote without the dashed top line, in every tone", () => {
    renderLayer([box({ tone: "ok" }), box({ key: "1-0", highlight: 1, tone: "ok", part: true, text: "metformin" })]);
    expect(screen.getByRole("button", { name: "increase metformin" })).not.toHaveClass("[border-top:1.5px_dashed_var(--color-ok)]");
    expect(screen.getByRole("button", { name: "metformin, part of the quote" })).toHaveClass("hl-ok", "[border-top:1.5px_dashed_var(--color-ok)]");
  });

  it("draws a quote with no finding behind it as decoration only", () => {
    const { container } = renderLayer([box({ keys: [] })]);
    expect(screen.queryByRole("button")).not.toBeInTheDocument();
    expect(container.querySelector("span")).toHaveAttribute("aria-hidden", "true");
  });

  it("rings the focused quote in ink, which shows on the white page in either theme", () => {
    renderLayer([box({ focused: true })]);
    const mark = screen.getByRole("button", { name: "increase metformin" });
    expect(mark).toHaveAttribute("data-focused");
    expect(mark).toHaveClass("outline-ink");
  });

  it("rings keyboard focus in dashed ink further out, so it never looks like the focused quote", () => {
    renderLayer([box({ focused: true })]);
    const mark = screen.getByRole("button", { name: "increase metformin" });
    expect(mark).toHaveClass("outline-2", "outline-offset-1");
    expect(mark).not.toHaveClass("outline-dashed");
    expect(mark).toHaveClass("focus-visible:outline-dashed", "focus-visible:outline-offset-3", "focus-visible:outline-ink");
  });
});
