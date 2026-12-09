import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import type { LevelChangeView } from "@/lib/api/types";
import { LevelChangeForm } from "../LevelChangeForm";
import { SAVED_SIGNATURE } from "./signatureFixture";

const WORDING = "I reviewed the billed and approved visit levels and the evidence shown";
const CHANGE: LevelChangeView = {
  billed: "99215",
  approved: "99214",
  shown: "Visit of 25 Nov 2026\nBilled level: 99215\nApproved level: 99214\nEvidence from the note:\n“increase metformin”",
  direction: "lower",
  answers: ["accept", "addendum"],
  steps: ["99213", "99214", "99215"],
};

function renderForm(change: LevelChangeView = CHANGE) {
  const onSend = vi.fn();
  render(
    <LevelChangeForm
      change={change}
      attestation={WORDING}
      pending={false}
      error={null}
      remembered={SAVED_SIGNATURE}
      providerName="Elena Varga, MD"
      onSend={onSend}
    />,
  );
  return { onSend, send: () => screen.getByRole("button", { name: "Send" }) };
}

describe("visit level confirmation", () => {
  it("offers accepting the lower level or adding an addendum, never disagreeing, and sends with the attestation", async () => {
    const user = userEvent.setup();
    const form = renderForm();
    expect(screen.getByText(/Approved level: 99214/)).toBeInTheDocument();
    expect(form.send()).toBeDisabled();

    expect(screen.getAllByRole("radio").map((radio) => radio.getAttribute("value"))).toEqual(["accept", "addendum"]);
    await user.click(screen.getByRole("radio", { name: "Accept 99214" }));
    expect(form.send()).toBeDisabled();
    await user.click(screen.getByRole("checkbox", { name: WORDING }));
    await user.click(form.send());

    expect(form.onSend).toHaveBeenCalledWith(
      { answer: "accept", comment: null, confirmed: true, attestation: WORDING },
      expect.objectContaining({ useSaved: true }),
    );
  });

  it("asks to approve the higher level or keep the billed one when the note supports more", async () => {
    const user = userEvent.setup();
    const form = renderForm({ ...CHANGE, billed: "99213", approved: "99214", direction: "raise", answers: ["approve", "keep"] });
    await user.click(screen.getByRole("radio", { name: "Keep 99213" }));
    await user.click(screen.getByRole("checkbox", { name: WORDING }));
    await user.click(form.send());

    expect(screen.getByRole("radio", { name: "Approve 99214" })).toBeInTheDocument();
    expect(form.onSend).toHaveBeenCalledWith(
      { answer: "keep", comment: null, confirmed: true, attestation: WORDING },
      expect.objectContaining({ useSaved: true }),
    );
  });

  it("offers only Accept 99309 for a 99310 the note supports as 99309, with no radio to pick", async () => {
    const user = userEvent.setup();
    const form = renderForm({ ...CHANGE, billed: "99310", approved: "99309", answers: ["accept"], steps: ["99308", "99309", "99310"] });
    const accept = screen.getByRole("button", { name: "Accept 99309" });

    expect(screen.queryByRole("radio")).not.toBeInTheDocument();
    expect(screen.queryByText("Add an addendum")).not.toBeInTheDocument();
    expect(accept).toBeDisabled();
    await user.click(screen.getByRole("checkbox", { name: WORDING }));
    await user.click(accept);

    expect(form.onSend).toHaveBeenCalledWith(
      { answer: "accept", comment: null, confirmed: true, attestation: WORDING },
      expect.objectContaining({ useSaved: true }),
    );
  });

  it("draws the levels as a ladder with the supported level filled and the billed level as a ring", () => {
    renderForm({ ...CHANGE, billed: "99310", approved: "99309", answers: ["accept"], steps: ["99308", "99309", "99310"] });
    const steps = within(screen.getByRole("list", { name: "Visit levels" })).getAllByRole("listitem");

    expect(steps.map((step) => step.textContent)).toEqual(["99308", "99309Supported", "99310Billed"]);
    expect(within(steps[2] as HTMLElement).getByText("Billed")).toHaveClass("text-bad-text");
  });

  it("draws no ladder when the two levels are not steps of one family", () => {
    renderForm({ ...CHANGE, steps: [] });
    expect(screen.queryByRole("list", { name: "Visit levels" })).not.toBeInTheDocument();
  });
});
