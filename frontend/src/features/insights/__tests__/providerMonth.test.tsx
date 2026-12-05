import { render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { getProviderMonth } from "@/lib/api/billing";
import { ProviderMonthPanel } from "../components/ProviderMonthPanel";

const search = vi.hoisted(() => ({ value: "" }));

vi.mock("next/navigation", () => ({
  useSearchParams: () => new URLSearchParams(search.value),
  usePathname: () => "/insights",
  useRouter: () => ({ replace: vi.fn(), push: vi.fn() }),
}));
vi.mock("@/lib/api/billing", () => ({ getProviderMonth: vi.fn() }));

const ROW = {
  provider_id: "p1",
  provider_name: "Elena Varga",
  notes: 3,
  matched: 2,
  billed_too_high: 1,
  billed_too_low: 0,
  asked: 1,
  flagged: 0,
  high_risk: 0,
  straight_to_billing: 1,
  copied_text: 0,
  accepted_lower: 0,
  added_addendum: 0,
  approved_higher: 0,
  kept_billed: 0,
};

describe("ProviderMonthPanel", () => {
  afterEach(() => {
    search.value = "";
    vi.mocked(getProviderMonth).mockReset();
  });

  it("reads the month in the address and shows its providers", async () => {
    search.value = "month=2026-09";
    vi.mocked(getProviderMonth).mockResolvedValue({ month: "2026-09", providers: [ROW] });

    render(<ProviderMonthPanel today="2026-11-30" />);

    const table = await screen.findByRole("table", { name: "Providers in September 2026" });
    expect(within(table).getByText("Elena Varga")).toBeInTheDocument();
    expect(getProviderMonth).toHaveBeenCalledWith("2026-09");
    expect(screen.getByRole("combobox", { name: "Month" })).toHaveTextContent("September 2026");
  });

  it("opens on the current month and says when nobody saw patients in it", async () => {
    vi.mocked(getProviderMonth).mockResolvedValue({ month: "2025-12", providers: [] });

    render(<ProviderMonthPanel today="2025-12-03" />);

    expect(await screen.findByText("No provider notes in this month")).toBeInTheDocument();
    expect(getProviderMonth).toHaveBeenCalledWith("2025-12");
  });
});
