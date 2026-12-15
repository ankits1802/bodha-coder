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

  it("says what to fill in when the project cannot be saved yet", () => {
    render(<RulesRow approved={0} needsProject onOpen={vi.fn()} />);
    expect(screen.getByRole("status")).toHaveTextContent("Fill in the name and dates above to add rules");
  });
});
