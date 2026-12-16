import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { setServiceTier } from "@/lib/api/hq";
import type { ServiceUsage } from "@/lib/api/types";
import { ServiceTierDialog } from "../ServiceTierDialog";
import { tierDraft, tierInput, tierPlans } from "../serviceTierForm";
import { PAGE } from "./practiceFixtures";

vi.mock("@/lib/api/hq", () => ({ setServiceTier: vi.fn() }));

const COMPLETE: ServiceUsage = { ...PAGE.service, tier: "complete", rate_cents: 50, default_rate_cents: 50, custom_rate: false };
const ENTERPRISE: ServiceUsage = { ...COMPLETE, rate_cents: 30, custom_rate: true, enterprise: true };

function renderDialog(usage: ServiceUsage, onSaved = vi.fn()) {
  render(<ServiceTierDialog practiceId="p1" practiceName="Lakeside" usage={usage} rates={PAGE.tier_rates} onClose={vi.fn()} onSaved={onSaved} />);
  return userEvent.setup();
}

describe("the service tier form", () => {
  it("starts from Complete, Enterprise at its arranged rate, or the Coding a practice is still on", () => {
    expect(tierDraft(COMPLETE)).toEqual({ plan: "complete", rate: "" });
    expect(tierDraft(ENTERPRISE)).toEqual({ plan: "enterprise", rate: "30" });
    expect(tierDraft(PAGE.service)).toEqual({ plan: "coding", rate: "15" });
  });

  it("offers Coding only to a practice already on it", () => {
    expect(tierPlans(COMPLETE)).toEqual(["complete", "enterprise"]);
    expect(tierPlans(ENTERPRISE)).toEqual(["complete", "enterprise"]);
    expect(tierPlans(PAGE.service)).toEqual(["complete", "enterprise", "coding"]);
  });

  it("sends Enterprise as Complete at a rate it needs, and Coding at its rate or the tier rate", () => {
    expect(tierInput({ plan: "complete", rate: "30" })).toEqual({ tier: "complete", rate_cents: null });
    expect(tierInput({ plan: "enterprise", rate: "30" })).toEqual({ tier: "complete", rate_cents: 30 });
    expect(tierInput({ plan: "enterprise", rate: " " })).toBeNull();
    expect(tierInput({ plan: "coding", rate: " " })).toEqual({ tier: "coding", rate_cents: null });
    expect(tierInput({ plan: "coding", rate: "0" })).toEqual({ tier: "coding", rate_cents: 0 });
    expect(tierInput({ plan: "enterprise", rate: "10000" })).toEqual({ tier: "complete", rate_cents: 10000 });
    const refused = ["10001", "0.5", "-1"].map((rate) => tierInput({ plan: "enterprise", rate }));
    expect(refused).toEqual([null, null, null]);
  });
});

describe("ServiceTierDialog", () => {
  beforeEach(() => vi.resetAllMocks());

  it("moves an Enterprise practice back to Complete at the listed rate", async () => {
    vi.mocked(setServiceTier).mockResolvedValue(undefined);
    const onSaved = vi.fn();
    const user = renderDialog(ENTERPRISE, onSaved);

    expect(screen.getByRole("combobox", { name: "Tier" })).toHaveTextContent("Enterprise");
    expect(screen.getByRole("textbox", { name: /Rate per chart in cents/ })).toHaveValue("30");
    await user.click(screen.getByRole("combobox", { name: "Tier" }));
    expect(screen.queryByRole("option", { name: /Coding/ })).not.toBeInTheDocument();
    await user.click(await screen.findByRole("option", { name: "Complete · $0.50" }));
    expect(screen.queryByRole("textbox", { name: /Rate per chart in cents/ })).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Save" }));

    expect(setServiceTier).toHaveBeenCalledWith("p1", { tier: "complete", rate_cents: null });
    expect(onSaved).toHaveBeenCalled();
  });

  it("arranges an Enterprise rate for a Complete practice and refuses one that is not whole cents", async () => {
    vi.mocked(setServiceTier).mockResolvedValue(undefined);
    const user = renderDialog(COMPLETE);

    await user.click(screen.getByRole("combobox", { name: "Tier" }));
    await user.click(await screen.findByRole("option", { name: "Enterprise" }));
    const rate = screen.getByRole("textbox", { name: /Rate per chart in cents/ });
    await user.type(rate, "12.5");
    await user.click(screen.getByRole("button", { name: "Save" }));
    expect(screen.getByText("Whole cents from 0 to 10000")).toBeInTheDocument();
    expect(setServiceTier).not.toHaveBeenCalled();

    await user.clear(rate);
    await user.type(rate, "30");
    await user.click(screen.getByRole("button", { name: "Save" }));
    expect(setServiceTier).toHaveBeenCalledWith("p1", { tier: "complete", rate_cents: 30 });
  });

  it("keeps a Coding practice on Coding or moves it to Complete", async () => {
    vi.mocked(setServiceTier).mockResolvedValue(undefined);
    const user = renderDialog(PAGE.service);

    expect(screen.getByRole("textbox", { name: "Rate per chart in cents, optional" })).toHaveAttribute("placeholder", "20");
    expect(screen.getByRole("combobox", { name: "Tier" })).toHaveTextContent("Coding · $0.20");
    await user.click(screen.getByRole("combobox", { name: "Tier" }));
    await user.click(await screen.findByRole("option", { name: "Complete · $0.50" }));
    await user.click(screen.getByRole("button", { name: "Save" }));

    expect(setServiceTier).toHaveBeenCalledWith("p1", { tier: "complete", rate_cents: null });
  });
});
