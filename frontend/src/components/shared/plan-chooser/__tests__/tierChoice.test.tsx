import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { CATALOG, CODING_SERVICE, COMPLETE_SERVICE, planStatus } from "@/components/shared/plan-cards/__tests__/planFixtures";
import type { PlanStatus } from "@/lib/api/types";
import type { BillingActions } from "../billingActions";
import { leaveFor } from "../leaveFor";
import { PlanChooser } from "../PlanChooser";

vi.mock("next/navigation", () => ({
  useSearchParams: () => new URLSearchParams(""),
  usePathname: () => "/settings/plan",
  useRouter: () => ({ replace: vi.fn(), push: vi.fn() }),
}));
vi.mock("../leaveFor", () => ({ leaveFor: vi.fn() }));

const CHECKOUT_URL = "https://checkout.stripe.com/c/pay/cs_test_1";
const LAPSED: Partial<PlanStatus> = { standing: "ended", trial_days_left: null, service: CODING_SERVICE };

function actions(): BillingActions {
  return {
    checkout: vi.fn().mockResolvedValue({ url: CHECKOUT_URL }),
    confirmPayPal: vi.fn(),
    changeTier: vi.fn(),
    portal: vi.fn(),
    cancel: vi.fn(),
  };
}

describe("choosing the tier at checkout", () => {
  beforeEach(() => {
    vi.resetAllMocks();
  });

  it("subscribes a lapsed practice on Coding to Coding, its current tier, unless it chooses otherwise", async () => {
    const chosen = actions();
    const user = userEvent.setup();
    render(<PlanChooser status={planStatus(LAPSED)} catalog={CATALOG} actions={chosen} service={CODING_SERVICE} onChanged={vi.fn()} />);
    const tiers = screen.getByRole("radiogroup", { name: "Service tier" });
    expect(screen.getByRole("radio", { name: "Coding" })).toHaveAttribute("aria-checked", "true");
    expect(tiers).toHaveTextContent("Complete");
    await user.click(screen.getByRole("button", { name: "Subscribe" }));
    await waitFor(() => expect(leaveFor).toHaveBeenCalledWith(CHECKOUT_URL));
    expect(chosen.checkout).toHaveBeenCalledWith("coding");
  });

  it("lets a practice on Coding in its trial subscribe to Complete instead", async () => {
    const chosen = actions();
    const user = userEvent.setup();
    render(<PlanChooser status={planStatus({ service: CODING_SERVICE })} catalog={CATALOG} actions={chosen} service={CODING_SERVICE} onChanged={vi.fn()} />);
    await user.click(screen.getByRole("radio", { name: "Complete" }));
    await user.click(screen.getByRole("button", { name: "Subscribe" }));
    await waitFor(() => expect(chosen.checkout).toHaveBeenCalledWith("complete"));
  });

  it("asks a practice on Complete for no tier", () => {
    render(<PlanChooser status={planStatus()} catalog={CATALOG} actions={actions()} service={COMPLETE_SERVICE} onChanged={vi.fn()} />);
    expect(screen.queryByRole("radiogroup", { name: "Service tier" })).not.toBeInTheDocument();
  });
});
