import { render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { getRoundAgreement } from "@/lib/api/quality";
import type { GroupAgreement } from "@/lib/api/types";
import { RoundAgreementPanel } from "../components/RoundAgreementPanel";

const search = vi.hoisted(() => ({ value: "" }));

vi.mock("next/navigation", () => ({
  useSearchParams: () => new URLSearchParams(search.value),
  usePathname: () => "/insights/quality",
  useRouter: () => ({ replace: vi.fn(), push: vi.fn() }),
}));
vi.mock("@/lib/api/quality", () => ({ getRoundAgreement: vi.fn() }));

const NO_RATE = { successes: 0, trials: 0, value: null, low: null, high: null };

function group(level_group: GroupAgreement["level_group"], counts: Partial<GroupAgreement>): GroupAgreement {
  return { level_group, rounds: 0, checked: 0, right: 0, not_right: 0, agreement: NO_RATE, ...counts };
}

describe("RoundAgreementPanel", () => {
  afterEach(() => {
    search.value = "";
    vi.mocked(getRoundAgreement).mockReset();
  });

  it("shows each visit level's rounds, checks and agreement with its interval for the chosen dates", async () => {
    search.value = "rounds_from=2026-10-01&rounds_to=2026-10-31";
    vi.mocked(getRoundAgreement).mockResolvedValue({
      from: "2026-10-01",
      to: "2026-10-31",
      groups: [
        group("level_correct", {
          rounds: 4,
          checked: 30,
          right: 27,
          not_right: 3,
          agreement: { successes: 27, trials: 30, value: 0.9, low: 0.743789, high: 0.9654 },
        }),
        group("billed_lower", { rounds: 1 }),
      ],
    });

    render(<RoundAgreementPanel today="2026-12-06" />);

    const table = await screen.findByRole("table", { name: "Agreement in sampled rounds by visit level" });
    expect(getRoundAgreement).toHaveBeenCalledWith("2026-10-01", "2026-10-31");
    const headers = within(table).getAllByRole("columnheader").map((cell) => cell.textContent);
    expect(headers).toEqual(["Visit level", "Rounds drawn", "Samples checked", "Right", "Not right", "Agreement"]);
    const [, green, orange] = within(table).getAllByRole("row") as [HTMLElement, HTMLElement, HTMLElement];
    expect(within(green).getAllByRole("cell").map((cell) => cell.textContent)).toEqual(["Level correct", "4", "30", "27", "3", "90% (74.4%–96.5%)"]);
    expect(within(orange).getAllByRole("cell").map((cell) => cell.textContent)).toEqual(["Billed lower", "1", "0", "0", "0", "—"]);
  });

  it("opens on the ninety days to today and says when no round was drawn", async () => {
    vi.mocked(getRoundAgreement).mockResolvedValue({
      from: "2026-09-08",
      to: "2026-12-06",
      groups: [group("level_correct", {}), group("billed_lower", {})],
    });

    render(<RoundAgreementPanel today="2026-12-06" />);

    expect(await screen.findByText("No sampled rounds in these dates")).toBeInTheDocument();
    expect(getRoundAgreement).toHaveBeenCalledWith("2026-09-08", "2026-12-06");
  });
});
