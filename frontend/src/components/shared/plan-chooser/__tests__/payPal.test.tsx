import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { CATALOG, COMPLETE_SERVICE, planStatus } from "@/components/shared/plan-cards/__tests__/planFixtures";
import type { BillingActions } from "../billingActions";
import { leaveFor } from "../leaveFor";
import { PlanChooser } from "../PlanChooser";
import { usePayPalReturn } from "../usePayPalReturn";

const navigation = vi.hoisted(() => ({ search: "", replace: vi.fn() }));

vi.mock("next/navigation", () => ({
  useSearchParams: () => new URLSearchParams(navigation.search),
  usePathname: () => "/settings/plan",
  useRouter: () => ({ replace: navigation.replace, push: vi.fn() }),
}));
vi.mock("../leaveFor", () => ({ leaveFor: vi.fn() }));

const APPROVE = "https://www.sandbox.paypal.com/agreements/approve?approval_session_id=AS-1";

function actions(): BillingActions {
  return {
    checkout: vi.fn().mockResolvedValue({ url: APPROVE }),
    confirmPayPal: vi.fn().mockResolvedValue(undefined),
    changeTier: null,
    portal: vi.fn(),
    cancel: vi.fn(),
  };
}

function Returning({ confirm }: { confirm: BillingActions["confirmPayPal"] }) {
  const paypal = usePayPalReturn(confirm);
  return <p>{paypal.error ?? "waiting"}</p>;
}

describe("paying with PayPal", () => {
  beforeEach(() => {
    vi.resetAllMocks();
    navigation.search = "";
  });

  it("offers a choice of payment only when PayPal is set up and checks out with the one chosen", async () => {
    const chosen = actions();
    const user = userEvent.setup();
    render(<PlanChooser status={planStatus()} catalog={{ ...CATALOG, providers: ["stripe", "paypal"] }} actions={chosen} service={COMPLETE_SERVICE} onChanged={vi.fn()} />);
    await user.click(screen.getByRole("radio", { name: "PayPal" }));
    await user.click(screen.getByRole("button", { name: "Subscribe" }));
    await waitFor(() => expect(leaveFor).toHaveBeenCalledWith(APPROVE));
    expect(chosen.checkout).toHaveBeenCalledWith("complete", "paypal");
  });

  it("shows no choice of payment with the card alone", async () => {
    const chosen = actions();
    const user = userEvent.setup();
    render(<PlanChooser status={planStatus()} catalog={CATALOG} actions={chosen} service={COMPLETE_SERVICE} onChanged={vi.fn()} />);
    expect(screen.queryByRole("radio", { name: "PayPal" })).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Subscribe" }));
    await waitFor(() => expect(chosen.checkout).toHaveBeenCalledWith("complete"));
  });

  it("saves the PayPal account once on return and then reads as a finished checkout", async () => {
    navigation.search = "checkout=paypal&state=S-1&approval_token_id=SETUP-1&approval_session_id=AS-1";
    const confirm = vi.fn().mockResolvedValue(undefined);
    const { rerender } = render(<Returning confirm={confirm} />);
    rerender(<Returning confirm={confirm} />);
    await waitFor(() => expect(navigation.replace).toHaveBeenCalledWith("/settings/plan?checkout=done", { scroll: false }));
    expect(confirm).toHaveBeenCalledTimes(1);
    expect(confirm).toHaveBeenCalledWith("SETUP-1", "S-1");
  });

  it("does nothing on a return that is not from PayPal", () => {
    navigation.search = "checkout=done";
    const confirm = vi.fn();
    render(<Returning confirm={confirm} />);
    expect(confirm).not.toHaveBeenCalled();
  });
});
