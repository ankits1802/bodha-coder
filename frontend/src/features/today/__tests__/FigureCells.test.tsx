import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import type { RemoteStatus } from "@/components/ui/RemoteView";
import type { Remote } from "@/hooks/useRemote";
import type { Role, TodayFigures } from "@/lib/api/types";
import type { SessionUser } from "@/lib/roles";
import { FigureCells } from "../components/FigureCells";

const ADMIN_FIGURES: TodayFigures = {
  level_correct_week: { correct: 41, read: 50 },
  samples: [
    { level_group: "level_correct", waiting: 3 },
    { level_group: "billed_lower", waiting: 0 },
  ],
  long_wait: 4,
};

function person(role: Role): SessionUser {
  return { role, billing_only: false, organizations: [] };
}

function remoteOf(state: RemoteStatus<TodayFigures>, reload = vi.fn()): Remote<TodayFigures> {
  return { state, refreshing: false, reload, replace: vi.fn(), edit: vi.fn() };
}

function success(data: TodayFigures): Remote<TodayFigures> {
  return remoteOf({ status: "success", data });
}

function cells(): { name: string; href: string | null }[] {
  const section = screen.getByRole("region", { name: "Checks" });
  return Array.from(section.children).map((cell) => ({
    name: (cell.textContent ?? "").replace(/\s+/g, " ").trim(),
    href: cell.getAttribute("href"),
  }));
}

describe("Today checks", () => {
  it("gives an admin the week's level correct share as text and opens the samples and the long waits", () => {
    render(<FigureCells remote={success(ADMIN_FIGURES)} user={person("admin")} />);
    expect(cells()).toEqual([
      { name: "Level correct this week, 82%, 41 of 50 visit levels", href: null },
      { name: "Level correct samples to check, 3", href: "/queue?group=level_correct" },
      { name: "Billed lower samples to check, 0", href: "/queue?group=billed_lower" },
      {
        name: "Waiting on provider more than 2 days, 4",
        href: "/queue?lane=provider&reason=waiting_on_provider&long_wait=1",
      },
    ]);
  });

  it("says no visit level was read yet instead of a share of nothing", () => {
    const quiet = { ...ADMIN_FIGURES, level_correct_week: { correct: 0, read: 0 } };
    render(<FigureCells remote={success(quiet)} user={person("admin")} />);
    expect(cells()[0]).toEqual({ name: "Level correct this week, —, No visit levels read yet", href: null });
  });

  it("shows a coder only the samples the server sent", () => {
    const coder = { level_correct_week: null, samples: [{ level_group: "level_correct", waiting: 2 }], long_wait: null } satisfies TodayFigures;
    render(<FigureCells remote={success(coder)} user={person("coder")} />);
    expect(cells()).toEqual([{ name: "Level correct samples to check, 2", href: "/queue?group=level_correct" }]);
  });

  it("shows nothing while loading and nothing when the server sends no figure", () => {
    const { container, rerender } = render(<FigureCells remote={remoteOf({ status: "loading" })} user={person("admin")} />);
    expect(container).toBeEmptyDOMElement();
    const empty = { level_correct_week: null, samples: [], long_wait: null } satisfies TodayFigures;
    rerender(<FigureCells remote={success(empty)} user={person("coder")} />);
    expect(container).toBeEmptyDOMElement();
  });

  it("says what failed and loads the figures again on Try again", async () => {
    const reload = vi.fn();
    render(<FigureCells remote={remoteOf({ status: "error", error: "Bodha could not load this" }, reload)} user={person("admin")} />);
    const panel = screen.getByRole("region", { name: "Checks" });
    expect(within(panel).getByRole("alert")).toHaveTextContent("Bodha could not load this");
    await userEvent.setup().click(within(panel).getByRole("button", { name: "Try again" }));
    expect(reload).toHaveBeenCalledTimes(1);
  });
});
