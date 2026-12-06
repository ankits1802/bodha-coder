import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { GroupCounts, Role } from "@/lib/api/types";
import type { SessionUser } from "@/lib/roles";
import { GroupCells } from "../components/GroupCells";

const COUNTS: GroupCounts = {
  level_correct: { total: 12, due_soon: 3 },
  billed_lower: { total: 4, due_soon: 0 },
  billed_higher: { total: 1250, due_soon: 1 },
};
const EMPTY: GroupCounts = {
  level_correct: { total: 0, due_soon: 0 },
  billed_lower: { total: 0, due_soon: 0 },
  billed_higher: { total: 0, due_soon: 0 },
};

function person(role: Role, billingOnly = false): SessionUser {
  return { role, billing_only: billingOnly, organizations: [] };
}

function section(): HTMLElement {
  return screen.getByRole("region", { name: "By visit level" });
}

function tiles(): { name: string; href: string | null }[] {
  return within(section())
    .queryAllByRole("link")
    .map((link) => ({ name: (link.textContent ?? "").replace(/\s+/g, " ").trim(), href: link.getAttribute("href") }));
}

describe("Today visit-level group tiles", () => {
  it("opens the queue filtered to each group, in the order level correct, billed lower, billed higher", () => {
    render(<GroupCells counts={COUNTS} user={person("coder")} />);
    expect(tiles()).toEqual([
      { name: "Level correct, 12, 3 due within a day", href: "/queue?group=level_correct" },
      { name: "Billed lower, 4, 0 due within a day", href: "/queue?group=billed_lower" },
      { name: "Billed higher, 1,250, 1 due within a day", href: "/queue?group=billed_higher" },
    ]);
  });

  it("shows every group with zero when nothing waits", () => {
    render(<GroupCells counts={EMPTY} user={person("admin")} />);
    expect(tiles().map((tile) => tile.name)).toEqual([
      "Level correct, 0, 0 due within a day",
      "Billed lower, 0, 0 due within a day",
      "Billed higher, 0, 0 due within a day",
    ]);
  });

  it("leaves every tile as plain text for a viewer and in a billing-only session", () => {
    const { unmount } = render(<GroupCells counts={COUNTS} user={person("viewer")} />);
    expect(tiles()).toEqual([]);
    expect(within(section()).getByText("Billed higher")).toBeInTheDocument();
    expect(within(section()).getByText("1,250")).toBeInTheDocument();
    unmount();
    render(<GroupCells counts={COUNTS} user={person("admin", true)} />);
    expect(tiles()).toEqual([]);
    expect(within(section()).getByText("3 due within a day")).toBeInTheDocument();
  });
});
