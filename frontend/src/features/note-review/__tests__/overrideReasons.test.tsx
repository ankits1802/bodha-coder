import { act, render, renderHook, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { reasonAtKey, reasonProblem } from "@/components/shared/reason-picker/reasonDraft";
import { DecisionOverride, OverrideStatus } from "../components/DecisionOverride";
import { OVERRIDE_REASONS, toOverride } from "../overrideReasons";
import type { Decisions } from "../useDecisions";
import { useOverridePrompt } from "../useOverridePrompt";
import { finding } from "./fixtures";

function renderPicker() {
  const onConfirm = vi.fn();
  const onCancel = vi.fn();
  render(<DecisionOverride subject="Hypertension" onConfirm={onConfirm} onCancel={onCancel} />);
  return { onConfirm, onCancel };
}

describe("override reasons", () => {
  it("maps the number keys 1 to 6 to the reasons in order", () => {
    const reasonForKey = (key: string) => reasonAtKey(OVERRIDE_REASONS, key);
    expect(["1", "2", "3", "4", "5", "6"].map(reasonForKey)).toEqual([
      "documentation",
      "payer_policy",
      "provider_answer",
      "coding_guideline",
      "clinical_context",
      "other",
    ]);
    expect(reasonForKey("7")).toBeNull();
    expect(reasonForKey("0")).toBeNull();
    expect(reasonForKey("a")).toBeNull();
  });

  it("needs a reason, a note for Other, and at most 500 characters", () => {
    expect(reasonProblem({ reason: null, note: "" })).toBe("choose");
    expect(reasonProblem({ reason: "other", note: "  " })).toBe("note");
    expect(reasonProblem({ reason: "payer_policy", note: "x".repeat(501) })).toBe("long");
    expect(toOverride({ reason: "payer_policy", note: "  " })).toEqual({ reason: "payer_policy", note: null });
    expect(toOverride({ reason: "other", note: " Contract 12 " })).toEqual({ reason: "other", note: "Contract 12" });
  });
});

describe("reason picker", () => {
  it("opens on the first reason, picks with a number key and confirms with Enter", async () => {
    const user = userEvent.setup();
    const { onConfirm } = renderPicker();
    expect(screen.getByRole("group", { name: "Reason for Hypertension" })).toBeInTheDocument();
    expect(screen.getByRole("radio", { name: /Documentation supports the billed code/ })).toHaveFocus();

    await user.keyboard("2");
    expect(screen.getByRole("radio", { name: /Payor policy/ })).toBeChecked();
    await user.keyboard("{Enter}");

    expect(onConfirm).toHaveBeenCalledWith({ reason: "payer_policy", note: null });
  });

  it("asks for a note before confirming Other", async () => {
    const user = userEvent.setup();
    const { onConfirm } = renderPicker();

    await user.keyboard("6{Enter}");
    expect(onConfirm).not.toHaveBeenCalled();
    expect(screen.getByText("Write a short note for Other.")).toBeInTheDocument();

    await user.click(screen.getByRole("textbox", { name: "Note" }));
    await user.keyboard("Payor contract 12{Enter}");
    expect(onConfirm).toHaveBeenCalledWith({ reason: "other", note: "Payor contract 12" });
  });

  it("types digits into the note instead of switching reasons", async () => {
    const user = userEvent.setup();
    const { onConfirm } = renderPicker();
    await user.keyboard("5");

    await user.click(screen.getByRole("textbox", { name: /Note/ }));
    await user.keyboard("Seen 3 times{Enter}");

    expect(onConfirm).toHaveBeenCalledWith({ reason: "clinical_context", note: "Seen 3 times" });
  });

  it("cancels the choice with Escape", async () => {
    const user = userEvent.setup();
    const { onConfirm, onCancel } = renderPicker();

    await user.keyboard("{Escape}");

    expect(onCancel).toHaveBeenCalledTimes(1);
    expect(onConfirm).not.toHaveBeenCalled();
  });
});

const UNLISTED = finding({ kind: "code_review", key: "cpt:99999", action: "review", code_before: "99999", choice: "accept", allowed: ["keep"], detail: { keep_with_reason: true } });

describe("reason status", () => {
  it("offers a reason on a billed code CMS does not list for the date before anything is chosen", async () => {
    const user = userEvent.setup();
    const onAdd = vi.fn();
    render(<OverrideStatus finding={UNLISTED} editable onAdd={onAdd} />);

    await user.click(screen.getByRole("button", { name: "Add reason" }));

    expect(screen.getByText("Reason needed")).toBeInTheDocument();
    expect(onAdd).toHaveBeenCalledTimes(1);
  });

  it("offers nothing on an unconfirmed diagnosis, which is fixed in the billed codes", () => {
    const code = finding({ key: "dx:R69", action: "review", code_before: "R69", choice: "accept", allowed: ["keep"] });
    const { container } = render(<OverrideStatus finding={code} editable onAdd={vi.fn()} />);
    expect(container).toBeEmptyDOMElement();
  });
});

describe("adding a reason", () => {
  it("keeps a billed code CMS does not list with the reason given", () => {
    const choose = vi.fn();
    const decisions: Decisions = { choose, acceptAll: vi.fn(), saved: vi.fn(async () => true), claimVersion: () => null, savingKey: null, error: null };
    const { result } = renderHook(() => useOverridePrompt(decisions));

    act(() => result.current.addReason(UNLISTED));
    expect(result.current.pending).toEqual({ finding: UNLISTED, choice: "keep" });
    act(() => result.current.confirm({ reason: "documentation", note: null }));

    expect(choose).toHaveBeenCalledWith(UNLISTED, "keep", { reason: "documentation", note: null });
  });
});
