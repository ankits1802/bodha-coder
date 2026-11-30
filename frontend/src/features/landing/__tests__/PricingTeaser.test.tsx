import { render, screen, within } from "@testing-library/react";
import { renderToString } from "react-dom/server";
import { beforeEach, describe, expect, it, vi } from "vitest";
import HomePage from "@/app/(marketing)/page";
import { CATALOG, CODING_TIER, COMPLETE_TIER, QUERIES_TIER } from "@/components/shared/plan-cards/__tests__/planFixtures";
import { forgetRemote } from "@/hooks/remoteCache";
import { PLAN_CATALOG_KEY } from "@/hooks/usePlanCatalog";
import { getPlanCatalog } from "@/lib/api/plan";
import { loadPlanCatalog } from "@/lib/api/planCatalogServer";
import type { PlanCatalog } from "@/lib/api/types";
import { PricingTeaser } from "../pricing/PricingTeaser";

vi.mock("@/lib/api/plan", () => ({ getPlanCatalog: vi.fn() }));
vi.mock("@/lib/api/planCatalogServer", () => ({ loadPlanCatalog: vi.fn() }));
vi.mock("@/lib/haptics", () => ({ haptic: vi.fn() }));

const RAISED: PlanCatalog = {
  ...CATALOG,
  tiers: [{ ...CODING_TIER, rate_cents: 25 }, QUERIES_TIER, { ...COMPLETE_TIER, rate_cents: 90 }],
  trial_days: 21,
};

function plans(): string[] {
  return within(screen.getByRole("list", { name: "Plans" }))
    .getAllByRole("listitem")
    .map((item) => item.textContent ?? "");
}

beforeEach(() => {
  vi.resetAllMocks();
  forgetRemote(PLAN_CATALOG_KEY);
  vi.mocked(getPlanCatalog).mockResolvedValue(CATALOG);
});

describe("PricingTeaser", () => {
  it("shows the trial and the three tiers priced per chart, and links to the pricing page", () => {
    render(<PricingTeaser catalog={CATALOG} />);
    expect(screen.getByRole("heading", { level: 2, name: "Start free. Pay per chart." })).toBeInTheDocument();
    expect(plans()).toEqual([
      "TrialFreefor 14 daysNo card needed",
      "Coding$0.20per chart",
      "Coding and questions$0.50per chart",
      "Complete$0.75per chart",
    ]);
    expect(screen.queryByText("Enterprise")).toBeNull();
    expect(screen.getByRole("link", { name: "See all plans" })).toHaveAttribute("href", "/pricing");
    expect(getPlanCatalog).not.toHaveBeenCalled();
  });

  it("takes every price and the trial length from the catalog it is given", () => {
    render(<PricingTeaser catalog={RAISED} />);
    expect(plans()).toEqual([
      "TrialFreefor 21 daysNo card needed",
      "Coding$0.25per chart",
      "Coding and questions$0.50per chart",
      "Complete$0.90per chart",
    ]);
  });

  it("puts the prices in the server-rendered HTML", () => {
    const html = renderToString(<PricingTeaser catalog={CATALOG} />);
    for (const text of ["Free", "for 14 days", "$0.20", "$0.75", "per chart"]) expect(html).toContain(text);
  });

  it("loads the catalog in the browser when the server had none", async () => {
    render(<PricingTeaser catalog={null} />);
    expect(await screen.findByText("$0.20")).toBeInTheDocument();
    expect(screen.getByText("$0.75")).toBeInTheDocument();
    expect(getPlanCatalog).toHaveBeenCalledTimes(1);
  });

  it("offers a retry when the browser cannot load the catalog either", async () => {
    vi.mocked(getPlanCatalog).mockRejectedValue(new Error("Network error"));
    render(<PricingTeaser catalog={null} />);
    expect(await screen.findByRole("button", { name: "Try again" })).toBeInTheDocument();
    expect(screen.queryByText("$0.20")).toBeNull();
    expect(screen.getByRole("link", { name: "See all plans" })).toHaveAttribute("href", "/pricing");
  });
});

describe("home route", () => {
  it("renders the landing page with the catalog the server loaded", async () => {
    vi.mocked(loadPlanCatalog).mockResolvedValue(CATALOG);
    const html = renderToString(await HomePage());
    expect(html).toContain("Pay per chart.");
    expect(html).toContain("$0.20");
    expect(getPlanCatalog).not.toHaveBeenCalled();
  });

  it("falls back to the browser fetch when the backend cannot be reached", async () => {
    vi.mocked(loadPlanCatalog).mockResolvedValue(null);
    render(await HomePage());
    expect(await screen.findByText("$0.75")).toBeInTheDocument();
    expect(getPlanCatalog).toHaveBeenCalledTimes(1);
  });
});
