import { render, screen } from "@testing-library/react";
import { renderToString } from "react-dom/server";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import PricingRoute from "@/app/(marketing)/pricing/page";
import { CATALOG } from "@/components/shared/plan-cards/__tests__/planFixtures";
import { forgetRemote } from "@/hooks/remoteCache";
import { PLAN_CATALOG_KEY } from "@/hooks/usePlanCatalog";
import { getPlanCatalog } from "@/lib/api/plan";
import { loadPlanCatalog } from "@/lib/api/planCatalogServer";
import { PricingPage } from "../pricing/PricingPage";

vi.mock("@/lib/api/plan", () => ({ getPlanCatalog: vi.fn() }));
vi.mock("@/lib/api/planCatalogServer", () => ({ loadPlanCatalog: vi.fn() }));
vi.mock("@/lib/haptics", () => ({ haptic: vi.fn() }));

const PAGE = "https://www.bodhaai.co/pricing";

interface Offer {
  url: string;
  price: string;
  priceCurrency: string;
  priceSpecification: { unitText: string; referenceQuantity: { value: number; unitCode: string } };
}

interface Product {
  "@type": string;
  name: string;
  description: string;
  offers: Offer[];
}

function structuredData(): { "@context": string; "@graph": Product[] } | null {
  const script = document.querySelector('script[type="application/ld+json"]');
  return script ? JSON.parse(script.textContent ?? "") : null;
}

beforeEach(() => {
  vi.resetAllMocks();
  forgetRemote(PLAN_CATALOG_KEY);
  vi.mocked(getPlanCatalog).mockResolvedValue(CATALOG);
  vi.stubEnv("SITE_URL", "https://www.bodhaai.co");
});

afterEach(() => {
  vi.unstubAllEnvs();
});

describe("PricingPage", () => {
  it("puts the trial, Complete at its price per chart and Enterprise by arrangement in the server-rendered HTML", () => {
    const html = renderToString(<PricingPage catalog={CATALOG} />);
    for (const text of ["Trial", "Complete", "$0.50", "per chart", "Enterprise", "rate arranged with Bodha"]) {
      expect(html).toContain(text);
    }
    for (const text of ["Coding", "$0.20", "$0.75"]) expect(html).not.toContain(text);
    expect(getPlanCatalog).not.toHaveBeenCalled();
  });

  it("describes each tier as a product with one offer per chart", () => {
    render(<PricingPage catalog={CATALOG} />);
    const data = structuredData();
    expect(data?.["@context"]).toBe("https://schema.org");
    const graph = data?.["@graph"] ?? [];
    expect(graph.map((product) => [product["@type"], product.name, product.description])).toEqual([
      [
        "Product",
        "Bodha Assure Complete",
        "Audit risk. Feedback for providers. Visit level (E/M). Risk adjustment (HCC). Diagnoses (ICD-10). Quality measures (MIPS)",
      ],
    ]);
    const offers = graph.flatMap((product) => product.offers);
    expect(offers.map((offer) => [offer.price, offer.priceCurrency, offer.priceSpecification.referenceQuantity.unitCode, offer.url])).toEqual([
      ["0.50", "USD", "C62", PAGE],
    ]);
    expect(offers.map((offer) => offer.priceSpecification.unitText)).toEqual(["per chart"]);
  });

  it("loads the plans in the browser when the server had none, without structured data", async () => {
    render(<PricingPage catalog={null} />);
    for (const name of ["Trial", "Complete", "Enterprise"]) {
      expect(await screen.findByRole("heading", { level: 3, name })).toBeInTheDocument();
    }
    expect(screen.getByText("$0.50")).toBeInTheDocument();
    expect(getPlanCatalog).toHaveBeenCalledTimes(1);
    expect(structuredData()).toBeNull();
  });

  it("starts a free trial from the trial and Complete and asks for a demo for enterprise", () => {
    render(<PricingPage catalog={CATALOG} />);
    const plans = screen.getByRole("region", { name: "Plans" });
    expect(plans.querySelectorAll('a[href="/sign-up"]')).toHaveLength(2);
    expect(screen.getByRole("button", { name: "Request a demo" })).toBeInTheDocument();
  });

  it("links Pricing from the nav and the sections back to the landing page", () => {
    render(<PricingPage catalog={CATALOG} />);
    expect(screen.getAllByRole("link", { name: "Pricing" })[0]).toHaveAttribute("href", "/pricing");
    expect(screen.getAllByRole("link", { name: "How it works" })[0]).toHaveAttribute("href", "/#how");
  });
});

describe("pricing route", () => {
  it("renders the catalog the server loaded", async () => {
    vi.mocked(loadPlanCatalog).mockResolvedValue(CATALOG);
    const html = renderToString(await PricingRoute());
    expect(html).toContain("$0.50");
    expect(html).toContain("application/ld+json");
    expect(getPlanCatalog).not.toHaveBeenCalled();
  });

  it("falls back to loading the plans in the browser when the backend cannot be reached", async () => {
    vi.mocked(loadPlanCatalog).mockResolvedValue(null);
    render(await PricingRoute());
    expect(await screen.findByText("$0.50")).toBeInTheDocument();
    expect(getPlanCatalog).toHaveBeenCalledTimes(1);
  });
});
