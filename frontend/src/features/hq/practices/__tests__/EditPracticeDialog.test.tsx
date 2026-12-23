import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { updatePractice } from "@/lib/api/hq";
import type { HqPractice } from "@/lib/api/types";
import { EditPracticeDialog } from "../EditPracticeDialog";

vi.mock("@/lib/api/hq", () => ({ updatePractice: vi.fn() }));

const PRACTICE = { id: "p1", name: "Lakeside", status: "active", plan: "trial", seats: 3, renews_on: null, time_zone: "America/Chicago" } as HqPractice;

describe("editing a practice", () => {
  it("says a name of one letter is too short instead of closing without saving it", () => {
    const [onClose, onSaved] = [vi.fn(), vi.fn()];
    render(<EditPracticeDialog practice={PRACTICE} onClose={onClose} onSaved={onSaved} />);
    fireEvent.change(screen.getByDisplayValue("Lakeside"), { target: { value: "L" } });

    fireEvent.click(screen.getByRole("button", { name: "Save" }));

    expect(screen.getByText("Use at least 2 characters")).toBeInTheDocument();
    expect(updatePractice).not.toHaveBeenCalled();
    expect(onClose).not.toHaveBeenCalled();
  });
});
