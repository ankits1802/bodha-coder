import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { ClaimBar } from "../components/ClaimBar";
import { reviewPermissions, type ReviewPermissions } from "../permissions";
import { APPROVE_TARGET } from "../useFindingFocus";
import type { ReviewActions } from "../useReviewActions";
import { finding, noteDetail } from "./fixtures";

const EM = finding({ kind: "em", key: "em", action: "lower", code_before: "99214", code_after: "99213", choice: "accept", allowed: ["accept", "keep"] });
const DETAIL = noteDetail([EM]);
const NONE = reviewPermissions(null, DETAIL);
const CODER: ReviewPermissions = { ...NONE, decide: true, approve: true, ask: true, flag: true };
const COMPLIANCE: ReviewPermissions = { ...NONE, decide: true, ask: true, compliance: true };

function renderBar(permissions: ReviewPermissions, questionCount: number, detail = DETAIL) {
  const handlers = { onAsk: vi.fn(), onFlag: vi.fn(), onKeep: vi.fn() };
  const actions = { pending: false, error: null, approve: vi.fn(), decideCompliance: vi.fn() } as unknown as ReviewActions;
  render(<ClaimBar detail={detail} permissions={permissions} actions={actions} questionCount={questionCount} {...handlers} />);
  return { ...handlers, actions, user: userEvent.setup() };
}

describe("the claim bar on a phone", () => {
  it("folds the claim behind a Claim button that says whether it is open", async () => {
    const { user } = renderBar(CODER, 0);
    const toggle = screen.getByRole("button", { name: "Claim" });
    const details = document.getElementById(toggle.getAttribute("aria-controls") ?? "");
    expect(toggle).toHaveAttribute("aria-expanded", "false");
    expect(details).toHaveTextContent("No codes yet");
    await user.click(toggle);
    expect(toggle).toHaveAttribute("aria-expanded", "true");
    await user.click(toggle);
    expect(toggle).toHaveAttribute("aria-expanded", "false");
  });

  it("keeps Flag for compliance in a More menu beside Approve and Ask for addendum", async () => {
    const { user, onFlag } = renderBar(CODER, 3);
    expect(screen.getByRole("button", { name: /^Approve 99213/ })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /^Ask for addendum · 3/ })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "More" }));
    await user.click(within(screen.getByRole("menu", { name: "More" })).getByRole("menuitem", { name: "Flag for compliance" }));
    expect(onFlag).toHaveBeenCalledOnce();
  });

  it("ends the bar with Approve, where focus lands after the last finding, and keeps Ask for addendum before it", async () => {
    const { user, onAsk, actions } = renderBar(CODER, 2);
    const approve = screen.getByRole("button", { name: /^Approve 99213/ });
    const ask = screen.getByRole("button", { name: /^Ask for addendum · 2/ });
    expect(ask.compareDocumentPosition(approve) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(approve).toHaveAttribute("data-target", APPROVE_TARGET);
    expect(ask).not.toHaveAttribute("data-target");
    await user.click(ask);
    expect(onAsk).toHaveBeenCalledOnce();
    expect(actions.approve).not.toHaveBeenCalled();
    await user.click(approve);
    expect(actions.approve).toHaveBeenCalledOnce();
  });

  it("names the billed code on Approve once the coder keeps it", () => {
    renderBar(CODER, 0, noteDetail([{ ...EM, choice: "keep" }]));
    expect(screen.getByRole("button", { name: /^Approve 99214/ })).toBeInTheDocument();
  });

  it("names Approve without a code when Bodha could not confirm one", () => {
    renderBar(CODER, 0, noteDetail([{ ...EM, action: "review", code_after: null }]));
    expect(screen.getByRole("button", { name: /^Approve/ }).textContent).not.toMatch(/[0-9]{5}/);
  });

  it("keeps compliance's Keep and Confirm side by side and Ask for addendum in the More menu", async () => {
    const { user, onAsk, onKeep, actions } = renderBar(COMPLIANCE, 0);
    const keep = screen.getByRole("button", { name: "Keep 99214" });
    const confirm = screen.getByRole("button", { name: /^Confirm 99213/ });
    expect(keep.compareDocumentPosition(confirm) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    await user.click(keep);
    expect(onKeep).toHaveBeenCalledOnce();
    await user.click(confirm);
    expect(actions.decideCompliance).toHaveBeenCalledWith("confirm", null);
    await user.click(screen.getByRole("button", { name: "More" }));
    await user.click(screen.getByRole("menuitem", { name: "Ask for addendum" }));
    expect(onAsk).toHaveBeenCalledOnce();
  });

  it("shows no More menu when there is nothing to put in it", () => {
    renderBar({ ...CODER, flag: false }, 0);
    expect(screen.queryByRole("button", { name: "More" })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: /^Approve/ })).toBeInTheDocument();
  });

  it("says the note is with compliance when a coder holds no action on it", () => {
    const held = { ...DETAIL, note: { ...DETAIL.note, lane: "compliance" as const } };
    renderBar(reviewPermissions("coder", held), 0, held);
    expect(screen.getByText("With compliance")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /^Approve/ })).not.toBeInTheDocument();
  });

  it("does not say so to compliance, who decide it", () => {
    const held = { ...DETAIL, note: { ...DETAIL.note, lane: "compliance" as const } };
    renderBar(COMPLIANCE, 0, held);
    expect(screen.queryByText("With compliance")).not.toBeInTheDocument();
  });
});
