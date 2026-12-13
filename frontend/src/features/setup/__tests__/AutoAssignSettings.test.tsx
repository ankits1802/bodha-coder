import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { saveReviewSettings } from "@/lib/api/practice";
import { ReviewSettingsPanel } from "../ReviewSettingsPanel";
import { CODERS, DEFAULTS } from "./reviewSettingsFixtures";

vi.mock("@/lib/api/practice", () => ({ saveReviewSettings: vi.fn() }));

const AUTO = "Assign new notes to coders automatically";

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

  it("says there are no active coders instead of offering all of them", async () => {
    const user = userEvent.setup();
    render(<ReviewSettingsPanel settings={{ ...DEFAULTS, auto_assign: true }} coders={[]} onSaved={vi.fn()} />);

    expect(screen.queryByRole("button", { name: "Coders All coders" })).not.toBeInTheDocument();
    const coders = screen.getByRole("button", { name: "Coders No active coders" });
    await user.click(coders);
    expect(screen.getAllByText("No active coders")).toHaveLength(2);
    const list = document.getElementById(coders.getAttribute("aria-controls") ?? "");
    expect(list).toBeInTheDocument();
    expect(within(list as HTMLElement).queryByRole("switch")).not.toBeInTheDocument();
  });
});
