import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { CATALOG, CODING_SERVICE, ENTERPRISE_SERVICE, planStatus, subscription } from "@/components/shared/plan-cards/__tests__/planFixtures";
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
    expect(within(summary).getByText(/^Trial · ends .+ · 3 days left$/)).toBeInTheDocument();
    expect(within(summary).getByText("1 of 2")).toBeInTheDocument();
    expect(within(summary).getByText("1 of 5")).toBeInTheDocument();
    expect(within(summary).getAllByText("Trial").length).toBeGreaterThan(0);
  });

  it("offers Complete per chart with Enterprise by arrangement, and checks out Complete", async () => {
    serve();
    vi.mocked(startCheckout).mockResolvedValue({ url: CHECKOUT_URL });
    const user = userEvent.setup();
    render(<PlanScreen />);
    const plans = await screen.findByRole("region", { name: "Plans" });
    expect(within(plans).getByRole("heading", { name: "Complete" })).toBeInTheDocument();
    expect(within(plans).getByText("$0.50")).toBeInTheDocument();
    expect(within(plans).getByText("rate arranged with Bodha")).toBeInTheDocument();
    expect(within(plans).getByRole("button", { name: "Contact sales" })).toBeInTheDocument();
    expect(within(plans).queryByText("Coding")).not.toBeInTheDocument();
    expect(screen.queryByRole("radio")).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Subscribe" }));
    expect(startCheckout).toHaveBeenCalledWith("complete");
    await waitFor(() => expect(leaveFor).toHaveBeenCalledWith(CHECKOUT_URL));
  });

  it("cannot start a checkout when no payment service is set up", async () => {
    serve(planStatus(), { ...CATALOG, providers: [] });
    render(<PlanScreen />);
    expect(await screen.findByRole("button", { name: "Subscribe" })).toBeDisabled();
    expect(screen.getByText("Online payment is not set up")).toBeInTheDocument();
  });

  it("keeps a subscriber on Coding at its rate until it moves itself to Complete", async () => {
    const paying = { plan: "per_chart" as const, standing: "active" as const, trial_days_left: null, subscription: subscription() };
    serve(planStatus({ ...paying, service: CODING_SERVICE }));
    vi.mocked(chooseTier).mockResolvedValue(undefined);
    const user = userEvent.setup();
    render(<PlanScreen />);
    const usage = await screen.findByRole("region", { name: "Service tier" });
    expect(usage).toHaveTextContent("Coding");
    expect(usage).toHaveTextContent("$0.20");
    await user.click(screen.getByRole("button", { name: "Move to Complete" }));
    expect(chooseTier).toHaveBeenCalledWith("complete");
    await waitFor(() => expect(getPlanStatus).toHaveBeenCalledTimes(2));
  });

  it("offers a subscriber already on Complete nothing to move to", async () => {
    serve(planStatus({ plan: "per_chart", standing: "active", trial_days_left: null, subscription: subscription() }));
    render(<PlanScreen />);
    expect(await screen.findByText("Current tier")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Move to/ })).not.toBeInTheDocument();
  });

  it("shows an Enterprise practice its own arranged rate as the current plan", async () => {
    serve(planStatus({ service: ENTERPRISE_SERVICE }));
    vi.mocked(startCheckout).mockResolvedValue({ url: CHECKOUT_URL });
    const user = userEvent.setup();
    render(<PlanScreen />);
    const plans = await screen.findByRole("region", { name: "Plans" });
    const enterprise = within(plans).getByRole("heading", { name: "Enterprise" }).closest("article") as HTMLElement;
    expect(within(enterprise).getByText("$0.30")).toBeInTheDocument();
    expect(within(enterprise).getByText("Current tier")).toBeInTheDocument();
    expect(within(plans).queryByRole("button", { name: "Contact sales" })).not.toBeInTheDocument();
    expect(screen.getByText("Your rate per chart was arranged with Bodha")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Subscribe" }));
    expect(startCheckout).toHaveBeenCalledWith("complete");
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
