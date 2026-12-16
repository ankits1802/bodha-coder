import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { ReasonPicker } from "../ReasonPicker";

const REASONS = ["documentation", "other"] as const;
const LABELS = { documentation: "Documentation supports it", other: "Other" };

describe("choosing a reason", () => {
  it("confirms once however long Enter is held", () => {
    const confirm = vi.fn();
    render(
      <ReasonPicker
        label="Why"
        reasons={REASONS}
        labels={LABELS}
        value={{ reason: "documentation", note: "" }}
        showProblem={false}
        onChange={vi.fn()}
        onConfirm={confirm}
      />,
    );
    const group = screen.getByRole("group", { name: "Why" });
    fireEvent.keyDown(group, { key: "Enter" });
    fireEvent.keyDown(group, { key: "Enter", repeat: true });
    fireEvent.keyDown(group, { key: "Enter", repeat: true });
    expect(confirm).toHaveBeenCalledTimes(1);
  });
});
