import { render, screen } from "@testing-library/react";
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
});
