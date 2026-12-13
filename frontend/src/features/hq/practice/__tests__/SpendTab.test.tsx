import { render, screen, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { getHqExpenditure } from "@/lib/api/hq";
import type { PracticeSpend } from "@/lib/api/types";
import { SpendTab } from "../SpendTab";
import { QUIET_SPEND } from "./practiceFixtures";

vi.mock("next/navigation", () => ({
  useSearchParams: () => new URLSearchParams(""),
  usePathname: () => "/hq/practices/p1",
  useRouter: () => ({ replace: vi.fn(), push: vi.fn() }),
}));
vi.mock("@/lib/api/hq", () => ({ getHqExpenditure: vi.fn() }));

const FIGURES = { notes: 1, input_tokens: 0, output_tokens: 0, cost_per_note_usd: null, unpriced_analyses: 0 };

describe("a practice's spend", () => {
  beforeEach(() => {
    vi.useFakeTimers({ toFake: ["Date"] });
    vi.setSystemTime(new Date("2026-11-28T12:00:00Z"));
  });

  it("splits the spend between regular work and each audit project", async () => {
    const practice = QUIET_SPEND.practices[0] as PracticeSpend;
    const work = [
      { project_id: null, project_name: null, ...FIGURES, analyses: 4, cost_usd: 1.2 },
      { project_id: "project-1", project_name: "Two-year chart review", ...FIGURES, analyses: 9, cost_usd: 3.4 },
    ];
    vi.mocked(getHqExpenditure).mockResolvedValue({ ...QUIET_SPEND, practices: [{ ...practice, work }] });
    render(<SpendTab scope={{ practice_id: "p1" }} />);

    const table = await screen.findByRole("table", { name: "Spend by work" });
    expect(within(table).getByText("Regular work").closest("tr")).toHaveTextContent("$1.20");
    const project = within(table).getByText("Two-year chart review").closest("tr");
    expect(project).toHaveTextContent("9");
    expect(project).toHaveTextContent("$3.40");
  });
});
