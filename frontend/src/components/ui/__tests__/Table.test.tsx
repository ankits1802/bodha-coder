import { render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { Table, Td, Th, Tr } from "../Table";
import { edgesOf, fadeClass, hiddenEdges, pinnedShadow } from "../useScrollEdges";

function widths(scroll: number, client: number): void {
  vi.spyOn(Element.prototype, "scrollWidth", "get").mockReturnValue(scroll);
  vi.spyOn(Element.prototype, "clientWidth", "get").mockReturnValue(client);
}

function Practices() {
  return (
    <Table label="Practices in the organization">
      <thead>
        <Tr>
          <Th>Practice</Th>
        </Tr>
      </thead>
      <tbody>
        <Tr>
          <Td>Synthetic Family Clinic</Td>
        </Tr>
      </tbody>
    </Table>
  );
}

describe("Table", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("lets the keyboard reach a table wider than its column so it can be scrolled", () => {
    widths(820, 358);
    render(<Practices />);
    const scroller = screen.getByRole("region", { name: "Practices in the organization" });
    expect(scroller).toHaveAttribute("tabindex", "0");
    expect(scroller).toContainElement(screen.getByRole("table", { name: "Practices in the organization" }));
  });

  it("fades the edge that hides more columns, never the edge holding pinned columns", () => {
    widths(820, 358);
    render(<Practices />);
    const region = screen.getByRole("region", { name: "Practices in the organization" });
    expect(region.parentElement?.querySelector("[data-edge='end']")).not.toBeNull();
    expect(region.parentElement?.querySelector("[data-edge='start']")).toBeNull();
    expect(fadeClass({ start: true, end: true })).toBe("fade-x");
    expect(hiddenEdges({ start: true, end: true }, "end")).toEqual({ start: true, end: false });
    expect(pinnedShadow({ start: false, end: true }, "end")).toBe("pinned-shadow-end");
    expect(pinnedShadow({ start: true, end: false }, "end")).toBe("");
    expect(edgesOf({ scrollWidth: 820, clientWidth: 358, scrollLeft: 462 })).toEqual({ start: true, end: false });
    expect(edgesOf({ scrollWidth: 640, clientWidth: 640, scrollLeft: 0 })).toEqual({ start: false, end: false });
  });

  it("adds no stop for the keyboard when the table fits", () => {
    widths(640, 640);
    render(<Practices />);
    expect(screen.queryByRole("region")).not.toBeInTheDocument();
    expect(screen.getByRole("table", { name: "Practices in the organization" }).parentElement).not.toHaveAttribute("tabindex");
  });
});
