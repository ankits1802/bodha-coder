import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { CATALOG, planStatus, subscription } from "@/components/shared/plan-cards/__tests__/planFixtures";
import { forgetRemote } from "@/hooks/remoteCache";
import { PLAN_CATALOG_KEY } from "@/hooks/usePlanCatalog";
import { PLAN_STATUS_KEY } from "@/hooks/usePlanStatus";
import { cancelSubscription, chooseTier, getPlanCatalog, getPlanStatus, openBillingPortal, startCheckout } from "@/lib/api/plan";
import { leaveFor } from "@/components/shared/plan-chooser/leaveFor";
import { PlanScreen } from "../PlanScreen";

vi.mock("next/navigation", () => ({
  useSearchParams: () => new URLSearchParams(""),
  usePathname: () => "/settings/plan",
  useRouter: () => ({ replace: vi.fn(), push: vi.fn() }),
}));
vi.mock("@/lib/api/plan", () => ({
  getPlanStatus: vi.fn(),
  getPlanCatalog: vi.fn(),
  startCheckout: vi.fn(),
  chooseTier: vi.fn(),
  openBillingPortal: vi.fn(),
  cancelSubscription: vi.fn(),
}));
vi.mock("@/components/shared/plan-chooser/leaveFor", () => ({ leaveFor: vi.fn() }));

const CHECKOUT_URL = "https://checkout.stripe.com/c/pay/cs_test_1";

function serve(status = planStatus(), catalog = CATALOG): void {
  vi.mocked(getPlanStatus).mockResolvedValue(status);
  vi.mocked(getPlanCatalog).mockResolvedValue(catalog);
}

describe("PlanScreen", () => {
  beforeEach(() => {
    vi.resetAllMocks();
    forgetRemote(PLAN_STATUS_KEY);
    forgetRemote(PLAN_CATALOG_KEY);
  });

  it("shows the trial with its days left and the use of each limit", async () => {
    serve();
    render(<PlanScreen />);
    const summary = await screen.findByRole("region", { name: "Current plan" });
    expect(within(summary).getByText("3 days left")).toBeInTheDocument();
    expect(within(summary).getByText("1 of 2")).toBeInTheDocument();
    expect(within(summary).getByText("1 of 5")).toBeInTheDocument();
    expect(within(summary).getAllByText("Trial").length).toBeGreaterThan(0);
  });

  it("chooses a tier priced per chart and leaves for checkout", async () => {
    serve();
    vi.mocked(startCheckout).mockResolvedValue({ url: CHECKOUT_URL });
    const user = userEvent.setup();
    render(<PlanScreen />);
    expect(await screen.findByRole("radio", { name: "Complete" })).toBeChecked();
    expect(screen.getByText("$0.20")).toBeInTheDocument();
    await user.click(screen.getByRole("radio", { name: "Coding" }));
    await user.click(screen.getByRole("button", { name: "Subscribe" }));
    expect(startCheckout).toHaveBeenCalledWith("coding");
    await waitFor(() => expect(leaveFor).toHaveBeenCalledWith(CHECKOUT_URL));
  });

  it("cannot start a checkout when no payment service is set up", async () => {
    serve(planStatus(), { ...CATALOG, providers: [] });
    render(<PlanScreen />);
    expect(await screen.findByRole("button", { name: "Subscribe" })).toBeDisabled();
    expect(screen.getByText("Online payment is not set up")).toBeInTheDocument();
  });

  it("lets a subscriber change tier and reads the plan again", async () => {
    serve(planStatus({ plan: "per_chart", standing: "active", trial_days_left: null, subscription: subscription() }));
    vi.mocked(chooseTier).mockResolvedValue(undefined);
    const user = userEvent.setup();
    render(<PlanScreen />);
    await screen.findByRole("radio", { name: "Complete" });
    expect(screen.queryByRole("button", { name: "Change tier" })).not.toBeInTheDocument();
    await user.click(screen.getByRole("radio", { name: "Coding and questions" }));
    await user.click(screen.getByRole("button", { name: "Change tier" }));
    expect(chooseTier).toHaveBeenCalledWith("queries");
    await waitFor(() => expect(getPlanStatus).toHaveBeenCalledTimes(2));
  });

  it("shows a rate arranged with Bodha on its tier and offers no other tier", async () => {
    const arranged = { tier: "complete" as const, rate_cents: 60, default_rate_cents: 75, custom_rate: true, month: "2026-11", charts: 0, amount_cents: 0 };
    serve(planStatus({ service: arranged }));
    render(<PlanScreen />);
    expect((await screen.findAllByText("$0.60")).length).toBeGreaterThan(0);
    expect(screen.queryByRole("radio")).not.toBeInTheDocument();
    expect(screen.getByText("Your rate per chart was arranged with Bodha")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Subscribe" })).toBeEnabled();
  });

  it("sends a card subscriber to the billing portal", async () => {
    serve(planStatus({ plan: "per_chart", standing: "active", trial_days_left: null, subscription: subscription() }));
    vi.mocked(openBillingPortal).mockResolvedValue({ url: "https://billing.stripe.com/p/session/test_1" });
    const user = userEvent.setup();
    render(<PlanScreen />);
    await user.click(await screen.findByRole("button", { name: "Manage billing" }));
    await waitFor(() => expect(leaveFor).toHaveBeenCalledWith("https://billing.stripe.com/p/session/test_1"));
    expect(screen.queryByRole("button", { name: "Subscribe" })).not.toBeInTheDocument();
  });

  it("lets a PayPal subscriber cancel at the end of the period after confirming", async () => {
    const paypal = subscription({ provider: "paypal", managed_by: "cancel" });
    serve(planStatus({ plan: "per_chart", standing: "active", trial_days_left: null, subscription: paypal }));
    vi.mocked(cancelSubscription).mockResolvedValue(undefined);
    const user = userEvent.setup();
    render(<PlanScreen />);
    await user.click(await screen.findByRole("button", { name: "Cancel at period end" }));
    const dialog = screen.getByRole("dialog", { name: "Cancel at the end of this period?" });
    await user.click(within(dialog).getByRole("button", { name: "Cancel subscription" }));
    expect(cancelSubscription).toHaveBeenCalledTimes(1);
    expect(await screen.findByText("Cancellation requested")).toBeInTheDocument();
  });
});
