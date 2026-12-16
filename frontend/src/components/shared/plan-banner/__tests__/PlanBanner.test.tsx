import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { forgetRemote } from "@/hooks/remoteCache";
import { PLAN_STATUS_KEY } from "@/hooks/usePlanStatus";
import { COMPLETE_TIER } from "@/lib/api/__tests__/serviceTier";
import { getPlanStatus } from "@/lib/api/plan";
import type { User } from "@/lib/api/types";
import { localIsoDate } from "@/lib/dates";
import { planStatus } from "../../plan-cards/__tests__/planFixtures";
import { bannerFor, dismissalKey } from "../bannerModel";
import { PlanBanner } from "../PlanBanner";

vi.mock("next/navigation", () => ({ usePathname: () => "/today" }));
vi.mock("@/lib/api/plan", () => ({ getPlanStatus: vi.fn() }));

const LAKESIDE = {
  id: "practice-1",
  name: "Lakeside Primary Care",
  checks: { em: true, icd: true, cdi: true, audit: true, mips: false, hcc: false },
  ...COMPLETE_TIER,
  can_send_texts: true,
  idle_minutes: 15,
  time_zone: "America/Chicago",
  ask_lower_acceptance: true,
  ask_raise_approval: false,
};
const ADMIN: User = { id: "user-1", name: "Dana Admin", email: "dana@example.com", role: "admin", billing_only: false, practice: LAKESIDE, practices: [] };
const HILLSIDE_ADMIN: User = { ...ADMIN, practice: { ...LAKESIDE, id: "practice-2", name: "Hillside Family Care" } };
const CODER: User = { ...ADMIN, id: "user-2", role: "coder" };

describe("bannerFor", () => {
  it("counts down the trial and warns in its last three days", () => {
    expect(bannerFor(planStatus({ trial_days_left: 5, ending_soon: false }))).toEqual({
      kind: "trial",
      tone: "ok",
      text: "Your trial ends in 5 days",
      action: "Choose a plan",
    });
    expect(bannerFor(planStatus({ trial_days_left: 3 }))?.tone).toBe("warn");
    expect(bannerFor(planStatus({ trial_days_left: 1 }))?.text).toBe("Your trial ends tomorrow");
    expect(bannerFor(planStatus({ trial_days_left: 0 }))?.text).toBe("Your trial ends today");
  });

  it("names the last day of access after a failed payment", () => {
    expect(bannerFor(planStatus({ standing: "past_due", renews_on: "2026-12-08", trial_days_left: null }))).toEqual({
      kind: "past_due",
      tone: "warn",
      text: "Payment failed. Access continues until 8 Dec 2026",
      action: "Update payment",
    });
  });

  it("stays away from a paying or managed practice", () => {
    expect(bannerFor(planStatus({ standing: "active", trial_days_left: null }))).toBeNull();
    expect(bannerFor(planStatus({ standing: "managed", trial_days_left: null }))).toBeNull();
  });

  it("leaves an ended plan to the plan screen", () => {
    expect(bannerFor(planStatus({ standing: "ended", trial_days_left: 0 }))).toBeNull();
  });
});

describe("PlanBanner", () => {
  beforeEach(() => {
    window.localStorage.clear();
    forgetRemote(PLAN_STATUS_KEY);
    vi.mocked(getPlanStatus).mockReset();
  });

  it("shows an admin the trial with a link to the plan and hides it until tomorrow", async () => {
    vi.mocked(getPlanStatus).mockResolvedValue(planStatus({ trial_days_left: 5 }));
    const user = userEvent.setup();
    const { unmount } = render(<PlanBanner user={ADMIN} />);
    expect(await screen.findByRole("status")).toHaveTextContent("Your trial ends in 5 days");
    expect(screen.getByRole("link", { name: "Choose a plan" })).toHaveAttribute("href", "/settings/plan");
    await user.click(screen.getByRole("button", { name: "Hide until tomorrow" }));
    expect(screen.queryByText("Your trial ends in 5 days")).not.toBeInTheDocument();
    expect(window.localStorage.getItem(dismissalKey("practice-1", "user-1"))).toBe(`trial:${localIsoDate()}`);
    unmount();
    render(<PlanBanner user={ADMIN} />);
    expect(screen.queryByText("Your trial ends in 5 days")).not.toBeInTheDocument();
  });

  it("hides only the banner it was asked to hide, in the practice it was hidden in", async () => {
    vi.mocked(getPlanStatus).mockResolvedValue(planStatus({ trial_days_left: 5 }));
    const user = userEvent.setup();
    const { unmount } = render(<PlanBanner user={ADMIN} />);
    await user.click(await screen.findByRole("button", { name: "Hide until tomorrow" }));
    unmount();

    forgetRemote(PLAN_STATUS_KEY);
    const elsewhere = render(<PlanBanner user={HILLSIDE_ADMIN} />);
    expect(await screen.findByRole("status")).toHaveTextContent("Your trial ends in 5 days");
    elsewhere.unmount();

    forgetRemote(PLAN_STATUS_KEY);
    vi.mocked(getPlanStatus).mockResolvedValue(planStatus({ standing: "past_due", renews_on: "2026-12-08", trial_days_left: null }));
    render(<PlanBanner user={ADMIN} />);
    expect(await screen.findByRole("status")).toHaveTextContent("Payment failed. Access continues until 8 Dec 2026");
  });

  it("asks nothing for another role", () => {
    render(<PlanBanner user={CODER} />);
    expect(getPlanStatus).not.toHaveBeenCalled();
    expect(screen.queryByRole("status")).not.toBeInTheDocument();
  });
});
