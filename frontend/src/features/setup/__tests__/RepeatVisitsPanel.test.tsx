import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { getRepeatVisits, saveRepeatVisits } from "@/lib/api/practice";
import { RepeatVisitsPanel } from "../RepeatVisitsPanel";

vi.mock("@/lib/api/practice", () => ({ getRepeatVisits: vi.fn(), saveRepeatVisits: vi.fn() }));

const DEFAULTS = {
  windows: [
    { visits: 3, days: 7 },
    { visits: 6, days: 30 },
    { visits: 10, days: 90 },
  ],
  skip_specialties: [],
};

describe("repeat visits panel", () => {
  afterEach(() => {
    vi.mocked(saveRepeatVisits).mockReset();
  });

  it("shows the three default windows and saves a fourth with a skipped specialty", async () => {
    const user = userEvent.setup();
    const chosen = { windows: [...DEFAULTS.windows, { visits: 2, days: 1 }], skip_specialties: ["Cardiology"] };
    vi.mocked(getRepeatVisits).mockResolvedValue(DEFAULTS);
    vi.mocked(saveRepeatVisits).mockResolvedValue({ windows: [{ visits: 2, days: 1 }, ...DEFAULTS.windows], skip_specialties: ["Cardiology"] });
    render(<RepeatVisitsPanel />);

    expect(await screen.findByRole("spinbutton", { name: "Days, window 3" })).toHaveValue(90);
    expect(screen.getByRole("button", { name: "Save" })).toBeDisabled();
    await user.click(screen.getByRole("button", { name: "Add window" }));
    expect(screen.getByRole("button", { name: "Save" })).toBeDisabled();
    await user.type(screen.getByRole("spinbutton", { name: "Visits, window 4" }), "2");
    await user.type(screen.getByRole("spinbutton", { name: "Days, window 4" }), "1");
    await user.type(screen.getByRole("textbox", { name: "Specialties not checked" }), "Cardiology");
    await user.click(screen.getByRole("button", { name: "Save" }));

    await waitFor(() => expect(saveRepeatVisits).toHaveBeenCalledWith(chosen));
    expect(await screen.findByRole("status")).toHaveTextContent("Saved");
    expect(screen.getByRole("spinbutton", { name: "Days, window 1" })).toHaveValue(1);
  });

  it("says why a window cannot be saved and allows at most five", async () => {
    const user = userEvent.setup();
    vi.mocked(getRepeatVisits).mockResolvedValue(DEFAULTS);
    render(<RepeatVisitsPanel />);

    const days = await screen.findByRole("spinbutton", { name: "Days, window 2" });
    await user.clear(days);
    await user.type(days, "7");
    expect(screen.getByText("Another window has these days")).toBeInTheDocument();
    expect(days).toHaveAttribute("aria-invalid", "true");
    expect(screen.getByRole("button", { name: "Save" })).toBeDisabled();

    await user.click(screen.getByRole("button", { name: "Add window" }));
    await user.click(screen.getByRole("button", { name: "Add window" }));
    expect(screen.getByRole("button", { name: "Add window" })).toBeDisabled();
    expect(saveRepeatVisits).not.toHaveBeenCalled();
  });

  it("can turn the check off by removing every window", async () => {
    const user = userEvent.setup();
    vi.mocked(getRepeatVisits).mockResolvedValue({ windows: [{ visits: 3, days: 7 }], skip_specialties: [] });
    vi.mocked(saveRepeatVisits).mockResolvedValue({ windows: [], skip_specialties: [] });
    render(<RepeatVisitsPanel />);

    await user.click(await screen.findByRole("button", { name: "Remove window 1" }));
    expect(screen.getByText("Repeat visits are not checked")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Save" }));

    await waitFor(() => expect(saveRepeatVisits).toHaveBeenCalledWith({ windows: [], skip_specialties: [] }));
  });
});
