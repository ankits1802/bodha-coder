import { render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { CODER } from "@/features/queue/__tests__/fixtures";
import { forgetRemote } from "@/hooks/remoteCache";
import { getBilling, getExports } from "@/lib/api/billing";
import { clearSession, setSession } from "@/lib/session/store";
import { BillingScreen } from "../BillingScreen";
import { billingWith, claimRow } from "./claimFixtures";

const search = vi.hoisted(() => ({ value: "" }));

vi.mock("next/navigation", () => ({
  useSearchParams: () => new URLSearchParams(search.value),
  usePathname: () => "/billing",
  useRouter: () => ({ replace: vi.fn(), push: vi.fn() }),
}));
vi.mock("@/lib/api/billing", () => ({ getBilling: vi.fn(), downloadClaimLines: vi.fn(), getExports: vi.fn(), downloadExport: vi.fn() }));

describe("billing Show filter", () => {
  beforeEach(() => {
    setSession({ access_token: "token", user: { ...CODER, role: "biller" } });
    vi.mocked(getExports).mockResolvedValue({ items: [], total: 0, offset: 0, page_size: 50 });
  });

  afterEach(() => {
    clearSession();
    vi.mocked(getBilling).mockReset();
    for (const key of ["ready:0", "today:0", "ready:100"]) forgetRemote(`billing:${key}`);
    search.value = "";
  });

  it("keeps the one filter, and focus on it, while the chosen view loads", async () => {
    vi.mocked(getBilling).mockImplementation((show) => (show === "today" ? new Promise(() => {}) : Promise.resolve(billingWith([claimRow("note-1", null)], null))));
    const { rerender } = render(<BillingScreen />);
    await screen.findByRole("region", { name: "Billing summary" });
    screen.getByRole("radio", { name: "Exported today" }).focus();

    search.value = "show=today";
    rerender(<BillingScreen />);

    expect(screen.getAllByRole("radiogroup", { name: "Show visits" })).toHaveLength(1);
    expect(screen.getByRole("radio", { name: "Exported today" })).toHaveFocus();
  });

  it("shows the filter once on a later page with no visits left", async () => {
    search.value = "offset=100";
    vi.mocked(getBilling).mockResolvedValue({ ...billingWith([], null), offset: 100, total: 100 });
    render(<BillingScreen />);
    await screen.findByRole("button", { name: "Previous" });

    expect(screen.getAllByRole("radiogroup", { name: "Show visits" })).toHaveLength(1);
  });
});
