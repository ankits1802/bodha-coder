import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { getRepeatVisits, saveRepeatVisits } from "@/lib/api/practice";
import type { RepeatVisits, RepeatVisitsInput } from "@/lib/api/types";
import { RepeatVisitsPanel } from "../RepeatVisitsPanel";

vi.mock("@/lib/api/practice", () => ({ getRepeatVisits: vi.fn(), saveRepeatVisits: vi.fn() }));

const DEFAULTS = {
  windows: [
    { visits: 4, days: 7 },
    { visits: 6, days: 30 },
    { visits: 10, days: 90 },
  ],
  skip_specialties: ["Cardiology"],
  include_facility_rounds: false,
};

function stored(settings: RepeatVisitsInput, copiedTextDays = 90): RepeatVisits {
  return { ...settings, copied_text_days: copiedTextDays };
}

function readOut(node: Node): string[] {
  if (node instanceof HTMLInputElement) return [`[${node.getAttribute("aria-label") ?? ""}]`];
  if (node instanceof HTMLButtonElement) return [node.getAttribute("aria-label") ?? node.textContent ?? ""];
  if (node.nodeType === Node.TEXT_NODE) return node.textContent?.trim() ? [node.textContent.trim()] : [];
  return Array.from(node.childNodes).flatMap(readOut);
}

describe("repeat visits panel", () => {
  afterEach(() => {
    vi.mocked(saveRepeatVisits).mockReset();
  });

  it("shows the three default windows and saves a fourth with a specialty named with a comma", async () => {
    const user = userEvent.setup();
    const specialties = ["Cardiology", "Surgery, General"];
    const chosen = { ...DEFAULTS, windows: [...DEFAULTS.windows, { visits: 2, days: 1 }], skip_specialties: specialties };
    vi.mocked(getRepeatVisits).mockResolvedValue(stored(DEFAULTS));
    vi.mocked(saveRepeatVisits).mockResolvedValue(stored({ ...chosen, windows: [{ visits: 2, days: 1 }, ...DEFAULTS.windows] }));
    render(<RepeatVisitsPanel />);

    expect(await screen.findByRole("spinbutton", { name: "Days, window 3" })).toHaveValue(90);
    expect(screen.getByRole("textbox", { name: "Specialties not checked" })).toHaveValue("Cardiology");
    expect(screen.getByRole("button", { name: "Save" })).toBeDisabled();
    await user.click(screen.getByRole("button", { name: "Add window" }));
    expect(screen.getByRole("button", { name: "Save" })).toBeDisabled();
    await user.type(screen.getByRole("spinbutton", { name: "Visits, window 4" }), "2");
    await user.type(screen.getByRole("spinbutton", { name: "Days, window 4" }), "1");
    await user.type(screen.getByRole("textbox", { name: "Specialties not checked" }), "{Enter}Surgery, General");
    await user.click(screen.getByRole("button", { name: "Save" }));

    await waitFor(() => expect(saveRepeatVisits).toHaveBeenCalledWith(chosen));
    expect(await screen.findByRole("status")).toHaveTextContent("Saved");
    expect(screen.getByRole("spinbutton", { name: "Days, window 1" })).toHaveValue(1);
  });

  it("reads each window as one line of two labelled number fields and Remove", async () => {
    vi.mocked(getRepeatVisits).mockResolvedValue(stored(DEFAULTS));
    render(<RepeatVisitsPanel />);

    const windows = within(await screen.findByRole("list", { name: "Windows" })).getAllByRole("listitem");
    expect(windows.map(readOut)).toEqual(
      [1, 2, 3].map((row) => [`[Visits, window ${row}]`, "visits within", `[Days, window ${row}]`, "days", `Remove window ${row}`]),
    );
    expect(within(windows[1]!).getByRole("spinbutton", { name: "Visits, window 2" })).toHaveValue(6);
    expect(within(windows[1]!).getByRole("spinbutton", { name: "Days, window 2" })).toHaveValue(30);
  });

  it("shows the copied text window the saved windows give", async () => {
    const user = userEvent.setup();
    const longer = { ...DEFAULTS, windows: [...DEFAULTS.windows.slice(0, 2), { visits: 10, days: 120 }] };
    vi.mocked(getRepeatVisits).mockResolvedValue(stored(DEFAULTS));
    vi.mocked(saveRepeatVisits).mockResolvedValue(stored(longer, 120));
    render(<RepeatVisitsPanel />);

    expect(await screen.findByText("Copied text window")).toBeInTheDocument();
    expect(screen.getByText("90 days")).toBeInTheDocument();
    const days = screen.getByRole("spinbutton", { name: "Days, window 3" });
    await user.clear(days);
    await user.type(days, "120");
    expect(screen.getByText("90 days")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Save" }));

    await waitFor(() => expect(saveRepeatVisits).toHaveBeenCalledWith(longer));
    expect(await screen.findByText("120 days")).toBeInTheDocument();
  });

  it("includes hospital rounds when the switch is turned on", async () => {
    const user = userEvent.setup();
    vi.mocked(getRepeatVisits).mockResolvedValue(stored(DEFAULTS));
    vi.mocked(saveRepeatVisits).mockResolvedValue(stored({ ...DEFAULTS, include_facility_rounds: true }));
    render(<RepeatVisitsPanel />);

    const rounds = await screen.findByRole("switch", { name: "Include hospital rounds" });
    expect(rounds).toHaveAttribute("aria-checked", "false");
    await user.click(rounds);
    await user.click(screen.getByRole("button", { name: "Save" }));

    await waitFor(() => expect(saveRepeatVisits).toHaveBeenCalledWith({ ...DEFAULTS, include_facility_rounds: true }));
    expect(screen.getByRole("switch", { name: "Include hospital rounds" })).toHaveAttribute("aria-checked", "true");
  });

  it("says why a window cannot be saved and allows at most five", async () => {
    const user = userEvent.setup();
    vi.mocked(getRepeatVisits).mockResolvedValue(stored(DEFAULTS));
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
    const one = { windows: [{ visits: 4, days: 7 }], skip_specialties: [], include_facility_rounds: false };
    vi.mocked(getRepeatVisits).mockResolvedValue(stored(one, 60));
    vi.mocked(saveRepeatVisits).mockResolvedValue(stored({ ...one, windows: [] }, 60));
    render(<RepeatVisitsPanel />);

    await user.click(await screen.findByRole("button", { name: "Remove window 1" }));
    expect(screen.getByText("Repeat visits are not checked")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Save" }));

    await waitFor(() => expect(saveRepeatVisits).toHaveBeenCalledWith({ ...one, windows: [] }));
    expect(screen.getByText("60 days")).toBeInTheDocument();
  });
});
