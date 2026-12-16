import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { RulesRow } from "../RulesRow";

describe("the Rules row on a new project", () => {
  it("opens the rules and says nothing more while the project can be saved", async () => {
    const onOpen = vi.fn();
    render(<RulesRow approved={2} onOpen={onOpen} />);
    await userEvent.click(screen.getByRole("button", { name: /Rules/ }));
    expect(onOpen).toHaveBeenCalledTimes(1);
    expect(screen.queryByRole("status")).toBeNull();
  });

  it("is the one button with nothing under it, since the form itself names a missing name or date", () => {
    const { container } = render(<RulesRow approved={0} onOpen={vi.fn()} />);
    expect(container.childElementCount).toBe(1);
    expect(container.firstElementChild).toBe(screen.getByRole("button", { name: /Rules/ }));
  });
});
