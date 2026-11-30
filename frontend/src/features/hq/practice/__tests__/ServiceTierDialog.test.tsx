import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { setServiceTier } from "@/lib/api/hq";
import { ServiceTierDialog } from "../ServiceTierDialog";
import { tierDraft, tierInput } from "../serviceTierForm";
import { PAGE } from "./practiceFixtures";

vi.mock("@/lib/api/hq", () => ({ setServiceTier: vi.fn() }));

function renderDialog(onSaved = vi.fn()) {
  render(
    <ServiceTierDialog
      practiceId="p1"
      practiceName="Lakeside"
      usage={PAGE.service}
      rates={PAGE.tier_rates}
      onClose={vi.fn()}
      onSaved={onSaved}
    />,
  );
  return userEvent.setup();
}

describe("the service tier form", () => {
  it("starts from the practice's tier and its own rate, and an empty rate means the tier rate", () => {
    expect(tierDraft(PAGE.service)).toEqual({ tier: "queries", rate: "40" });
    expect(tierDraft({ ...PAGE.service, custom_rate: false, rate_cents: 50 })).toEqual({ tier: "queries", rate: "" });
    expect(tierInput({ tier: "coding", rate: " " })).toEqual({ tier: "coding", rate_cents: null });
    expect(tierInput({ tier: "coding", rate: "0" })).toEqual({ tier: "coding", rate_cents: 0 });
    expect(tierInput({ tier: "complete", rate: "10000" })).toEqual({ tier: "complete", rate_cents: 10000 });
    expect([tierInput({ tier: "coding", rate: "10001" }), tierInput({ tier: "coding", rate: "0.5" }), tierInput({ tier: "coding", rate: "-1" })]).toEqual([null, null, null]);
  });
});

describe("ServiceTierDialog", () => {
  beforeEach(() => vi.resetAllMocks());

  it("saves the chosen tier with the tier rate when the rate is cleared", async () => {
    vi.mocked(setServiceTier).mockResolvedValue(undefined);
    const onSaved = vi.fn();
    const user = renderDialog(onSaved);

    expect(screen.getByRole("combobox", { name: "Tier" })).toHaveTextContent("Coding and questions · $0.50");
    await user.click(screen.getByRole("combobox", { name: "Tier" }));
    await user.click(await screen.findByRole("option", { name: "Complete · $0.75" }));
    await user.clear(screen.getByRole("textbox", { name: /Rate per chart in cents/ }));
    await user.click(screen.getByRole("button", { name: "Save" }));

    expect(setServiceTier).toHaveBeenCalledWith("p1", { tier: "complete", rate_cents: null });
    expect(onSaved).toHaveBeenCalled();
  });

  it("refuses a rate that is not whole cents and sends nothing", async () => {
    const user = renderDialog();

    const rate = screen.getByRole("textbox", { name: /Rate per chart in cents/ });
    await user.clear(rate);
    await user.type(rate, "12.5");
    await user.click(screen.getByRole("button", { name: "Save" }));

    expect(screen.getByText("Whole cents from 0 to 10000")).toBeInTheDocument();
    expect(setServiceTier).not.toHaveBeenCalled();
  });
});
