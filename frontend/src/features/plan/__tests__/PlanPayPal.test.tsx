import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { CATALOG, planStatus } from "@/components/shared/plan-cards/__tests__/planFixtures";
import { forgetRemote } from "@/hooks/remoteCache";
import { PLAN_CATALOG_KEY } from "@/hooks/usePlanCatalog";
import { PLAN_STATUS_KEY } from "@/hooks/usePlanStatus";
import { confirmPayPal, getPlanCatalog, getPlanStatus } from "@/lib/api/plan";
import { PlanScreen } from "../PlanScreen";

vi.mock("next/navigation", () => ({
  useSearchParams: () => new URLSearchParams("checkout=paypal&state=S-1&approval_token_id=SETUP-1&approval_session_id=AS-1"),
  usePathname: () => "/settings/plan",
  useRouter: () => ({ replace: vi.fn(), push: vi.fn() }),
}));
vi.mock("@/lib/api/plan", () => ({
  getPlanStatus: vi.fn(),
  getPlanCatalog: vi.fn(),
  confirmPayPal: vi.fn(),
  startCheckout: vi.fn(),
  chooseTier: vi.fn(),
  openBillingPortal: vi.fn(),
  cancelSubscription: vi.fn(),
}));

describe("PlanScreen on the way back from PayPal", () => {
  beforeEach(() => {
    vi.resetAllMocks();
    forgetRemote(PLAN_STATUS_KEY);
    forgetRemote(PLAN_CATALOG_KEY);
  });

  it("says PayPal is being confirmed while it is", async () => {
    vi.mocked(getPlanStatus).mockResolvedValue(planStatus());
    vi.mocked(getPlanCatalog).mockResolvedValue(CATALOG);
    vi.mocked(confirmPayPal).mockReturnValue(new Promise(() => undefined));
    render(<PlanScreen />);
    expect((await screen.findByText("Confirming PayPal")).closest("[role=status]")).not.toBeNull();
    expect(confirmPayPal).toHaveBeenCalledWith("SETUP-1", "S-1");
  });
});
