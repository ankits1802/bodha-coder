import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { saveReviewSettings } from "@/lib/api/practice";
import type { CoderOption, ReviewSettings } from "@/lib/api/types";
import { ReviewSettingsPanel } from "../ReviewSettingsPanel";
import { chooseSample, percentDraft, sampleChoice } from "../reviewSettingsForm";

vi.mock("@/lib/api/practice", () => ({ saveReviewSettings: vi.fn() }));

const DEFAULTS: ReviewSettings = {
  ask_lower_acceptance: true,
  ask_raise_approval: false,
  sample_percent_correct: 5,
  sample_percent_lower: 10,
  sample_pass_percent: 95,
  auto_assign: false,
  auto_assign_coders: [],
};
const CODERS: CoderOption[] = [
  { id: "coder-avery", name: "Avery Lane" },
  { id: "coder-blake", name: "Blake Moss" },
];
const AUTO = "Assign new notes to coders automatically";
const LOWER = "Ask the provider to accept a lower visit level";
const RAISE = "Ask the provider to approve a higher visit level";
const CORRECT = "Sample of level-correct notes";
const BILLED_LOWER = "Sample of billed-lower notes";
const PASS = "Pass mark, %";

function presets(name: string) {
  return within(screen.getByRole("radiogroup", { name }));
}

describe("review workflow settings", () => {
  it("shows the two sample shares as presets and the pass mark as a field", () => {
    render(<ReviewSettingsPanel settings={DEFAULTS} coders={CODERS} onSaved={vi.fn()} />);

    expect(presets(CORRECT).getAllByRole("radio").map((radio) => radio.textContent)).toEqual(["2%", "5%", "10%", "Other"]);
    expect(presets(CORRECT).getByRole("radio", { name: "5%" })).toHaveAttribute("aria-checked", "true");
    expect(presets(BILLED_LOWER).getByRole("radio", { name: "10%" })).toHaveAttribute("aria-checked", "true");
    expect(screen.queryByRole("textbox", { name: `${CORRECT}, %` })).not.toBeInTheDocument();
    expect(screen.getByRole("textbox", { name: PASS })).toHaveValue("95");
  });

  it("saves a switch and a preset sample size", async () => {
    const user = userEvent.setup();
    const onSaved = vi.fn();
    const next = { ...DEFAULTS, ask_raise_approval: true, sample_percent_correct: 2 };
    vi.mocked(saveReviewSettings).mockResolvedValue(next);
    render(<ReviewSettingsPanel settings={DEFAULTS} coders={CODERS} onSaved={onSaved} />);
    expect(screen.getByRole("switch", { name: LOWER })).toHaveAttribute("aria-checked", "true");
    expect(screen.getByRole("button", { name: "Save" })).toBeDisabled();

    await user.click(screen.getByRole("switch", { name: RAISE }));
    await user.click(presets(CORRECT).getByRole("radio", { name: "2%" }));
    await user.click(screen.getByRole("button", { name: "Save" }));

    expect(saveReviewSettings).toHaveBeenCalledWith(next);
    expect(onSaved).toHaveBeenCalled();
  });

  it("shows the number field under Other and saves the share typed there", async () => {
    const user = userEvent.setup();
    vi.mocked(saveReviewSettings).mockResolvedValue({ ...DEFAULTS, sample_percent_lower: 25 });
    render(<ReviewSettingsPanel settings={DEFAULTS} coders={CODERS} onSaved={vi.fn()} />);

    await user.click(presets(BILLED_LOWER).getByRole("radio", { name: "Other" }));
    const field = screen.getByRole("textbox", { name: `${BILLED_LOWER}, %` });
    expect(field).toHaveValue("10");
    expect(screen.getByRole("button", { name: "Save" })).toBeDisabled();
    await user.clear(field);
    await user.type(field, "25");
    await user.click(screen.getByRole("button", { name: "Save" }));

    expect(saveReviewSettings).toHaveBeenCalledWith({ ...DEFAULTS, sample_percent_lower: 25 });
  });

  it("opens on Other with the stored share when it is not a preset, and refuses one over 100", async () => {
    const user = userEvent.setup();
    render(<ReviewSettingsPanel settings={{ ...DEFAULTS, sample_percent_correct: 7 }} coders={CODERS} onSaved={vi.fn()} />);

    expect(presets(CORRECT).getByRole("radio", { name: "Other" })).toHaveAttribute("aria-checked", "true");
    const field = screen.getByRole("textbox", { name: `${CORRECT}, %` });
    expect(field).toHaveValue("7");
    await user.clear(field);
    await user.type(field, "150");

    expect(screen.getByText("Use a whole number from 0 to 100")).toBeInTheDocument();
    expect(field).toHaveAttribute("aria-invalid", "true");
    expect(screen.getByRole("button", { name: "Save" })).toBeDisabled();
  });

  it("refuses a pass mark under 50 beside the field and keeps Save off", async () => {
    const user = userEvent.setup();
    render(<ReviewSettingsPanel settings={DEFAULTS} coders={CODERS} onSaved={vi.fn()} />);

    await user.clear(screen.getByRole("textbox", { name: PASS }));
    await user.type(screen.getByRole("textbox", { name: PASS }), "40");

    expect(screen.getByText("Use a whole number from 50 to 100")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Save" })).toBeDisabled();
  });
});

describe("automatic assignment", () => {
  it("turns on for every coder, and a coder switched off leaves only the chosen ones", async () => {
    const user = userEvent.setup();
    const chosen = { ...DEFAULTS, auto_assign: true, auto_assign_coders: ["coder-avery"] };
    vi.mocked(saveReviewSettings).mockResolvedValue(chosen);
    render(<ReviewSettingsPanel settings={DEFAULTS} coders={CODERS} onSaved={vi.fn()} />);
    expect(screen.getByRole("switch", { name: AUTO })).toHaveAttribute("aria-checked", "false");
    expect(screen.queryByRole("button", { name: /^Coders/ })).not.toBeInTheDocument();

    await user.click(screen.getByRole("switch", { name: AUTO }));
    await user.click(screen.getByRole("button", { name: "Coders All coders" }));
    await user.click(screen.getByRole("switch", { name: "Assign new notes to Blake Moss" }));

    expect(screen.getByRole("button", { name: "Coders 1 of 2 coders" })).toHaveAttribute("aria-expanded", "true");
    expect(screen.getByRole("switch", { name: "Assign new notes to Avery Lane" })).toBeDisabled();
    await user.click(screen.getByRole("button", { name: "Save" }));
    expect(saveReviewSettings).toHaveBeenCalledWith(chosen);
  });

  it("leaves out a chosen coder who is no longer an active coder", async () => {
    const user = userEvent.setup();
    const stored = { ...DEFAULTS, auto_assign: true, auto_assign_coders: ["coder-blake", "coder-gone"] };
    vi.mocked(saveReviewSettings).mockResolvedValue({ ...stored, auto_assign_coders: ["coder-blake"] });
    render(<ReviewSettingsPanel settings={stored} coders={CODERS} onSaved={vi.fn()} />);

    expect(screen.getByRole("button", { name: "Coders 1 of 2 coders" })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Save" }));
    expect(saveReviewSettings).toHaveBeenCalledWith({ ...stored, auto_assign_coders: ["coder-blake"] });
  });
});

describe("sample presets", () => {
  it("keeps Other chosen while its number happens to match a preset", () => {
    const draft = chooseSample(percentDraft(DEFAULTS, CODERS), "sample_percent_correct", "other");
    expect(sampleChoice(draft, "sample_percent_correct")).toBe("other");
    expect(draft.sample_percent_correct).toBe("5");
    const back = chooseSample(draft, "sample_percent_correct", "10");
    expect([sampleChoice(back, "sample_percent_correct"), back.sample_percent_correct]).toEqual(["10", "10"]);
  });
});
