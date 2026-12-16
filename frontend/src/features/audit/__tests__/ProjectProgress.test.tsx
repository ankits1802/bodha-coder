import { fireEvent, render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { AuditProjectDetail } from "@/lib/api/types";
import { ProjectProgress } from "../components/ProjectFigures";
import { PROJECT } from "./auditFixtures";

const REASON = "Visit levels before 1 Jan 2023 follow the older E/M rules";

function detail(failed: number, outside = 0): AuditProjectDetail {
  return {
    ...PROJECT,
    state: failed > 0 ? "incomplete" : "ready",
    figures: { ...PROJECT.figures, read: 9800, unread: 0, failed },
    minutes_left: 0,
    codes: ["99310"],
    failures: failed > 0 ? [{ reason: REASON, notes: failed }] : [],
    outside_codes: outside,
    flags: { threshold: 6, patients: 0, seen_often: [], share: null },
  };
}

describe("project progress", () => {
  it("folds the notes Bodha could not read under one row that opens to each reason and its count", () => {
    render(<ProjectProgress project={detail(40)} />);

    const row = screen.getByRole("button", { name: /40 notes could not be read/ });
    expect(row).toHaveAttribute("aria-expanded", "false");
    fireEvent.click(row);

    const reasons = screen.getByRole("list", { name: "Notes not read" });
    expect(within(reasons).getByText(REASON)).toBeInTheDocument();
    expect(within(reasons).getByText("40 notes")).toBeInTheDocument();
  });

  it("shows no failure row when every note was read", () => {
    render(<ProjectProgress project={detail(0)} />);

    expect(screen.queryByRole("button", { name: /could not be read/ })).not.toBeInTheDocument();
    expect(screen.queryByText(/outside the project's codes/)).not.toBeInTheDocument();
  });

  it("counts the notes set aside after the read as billed outside the project's codes", () => {
    render(<ProjectProgress project={detail(0, 3)} />);

    expect(screen.getByText("3 notes billed outside the project's codes, set aside")).toBeInTheDocument();
  });
});
