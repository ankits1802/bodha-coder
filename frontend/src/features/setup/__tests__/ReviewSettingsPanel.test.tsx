import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { saveReviewSettings } from "@/lib/api/practice";
import type { ReviewSettings } from "@/lib/api/types";
import { ReviewSettingsPanel } from "../ReviewSettingsPanel";

vi.mock("@/lib/api/practice", () => ({ saveReviewSettings: vi.fn() }));

const DEFAULTS: ReviewSettings = {
  ask_lower_acceptance: true,
  ask_raise_approval: false,
  sample_percent_correct: 5,
  sample_percent_lower: 10,
  sample_pass_percent: 95,
};
const LOWER = "Ask the provider to accept a lower visit level";
const RAISE = "Ask the provider to approve a higher visit level";
const CORRECT = "Sample of level-correct notes, %";
const PASS = "Pass mark, %";

describe("review workflow settings", () => {
  it("shows the defaults, then saves a switch and a new sample size", async () => {
    const user = userEvent.setup();
    const onSaved = vi.fn();
    const next = { ...DEFAULTS, ask_raise_approval: true, sample_percent_correct: 2 };
    vi.mocked(saveReviewSettings).mockResolvedValue(next);
    render(<ReviewSettingsPanel settings={DEFAULTS} onSaved={onSaved} />);
    expect(screen.getByRole("switch", { name: LOWER })).toHaveAttribute("aria-checked", "true");
    expect(screen.getByRole("button", { name: "Save" })).toBeDisabled();

    await user.click(screen.getByRole("switch", { name: RAISE }));
    await user.clear(screen.getByRole("textbox", { name: CORRECT }));
    await user.type(screen.getByRole("textbox", { name: CORRECT }), "2");
    await user.click(screen.getByRole("button", { name: "Save" }));

    expect(saveReviewSettings).toHaveBeenCalledWith(next);
    expect(onSaved).toHaveBeenCalled();
  });

  it("refuses a pass mark under 50 beside the field and keeps Save off", async () => {
    const user = userEvent.setup();
    render(<ReviewSettingsPanel settings={DEFAULTS} onSaved={vi.fn()} />);

    await user.clear(screen.getByRole("textbox", { name: PASS }));
    await user.type(screen.getByRole("textbox", { name: PASS }), "40");

    expect(screen.getByText("Use a whole number from 50 to 100")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Save" })).toBeDisabled();
  });
});
