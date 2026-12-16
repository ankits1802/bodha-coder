import { fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it, vi } from "vitest";
import { draftProjectRules, getProjectRules } from "@/lib/api/audits";
import { RulesPanel } from "../RulesEditor";
import { useProjectRules } from "../useProjectRules";
import { NO_RULES } from "./ruleFixtures";

vi.mock("@/lib/api/audits", () => ({
  getProjectRules: vi.fn(),
  draftProjectRules: vi.fn(),
  approveProjectRule: vi.fn(),
  editProjectRule: vi.fn(),
  removeProjectRule: vi.fn(),
  includeProjectRule: vi.fn(),
  excludeProjectRule: vi.fn(),
}));

function ClosablePanel() {
  const state = useProjectRules("project-10");
  const [open, setOpen] = useState(true);
  return (
    <>
      <button type="button" onClick={() => setOpen(!open)}>
        Toggle
      </button>
      {open ? <RulesPanel state={state} /> : null}
    </>
  );
}

describe("RulesPanel", () => {
  it("keeps the request and what Bodha could not map while the drawer holding it is closed", async () => {
    vi.mocked(getProjectRules).mockResolvedValue(NO_RULES);
    vi.mocked(draftProjectRules).mockResolvedValue({ rules: [], unmapped: [{ text: "Note how long each call lasted.", reason: "not_recorded" }] });
    render(<ClosablePanel />);
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText("What should Bodha look for?"), "Note how long each call lasted.");
    await user.click(screen.getByRole("button", { name: "Turn into rules" }));
    await screen.findByText("Note how long each call lasted. · A note doesn't record it in a way Bodha can check");
    fireEvent.change(screen.getByLabelText("What should Bodha look for?"), { target: { value: "Flag 99310 visits." } });

    await user.click(screen.getByRole("button", { name: "Toggle" }));
    await user.click(screen.getByRole("button", { name: "Toggle" }));

    expect(screen.getByLabelText("What should Bodha look for?")).toHaveValue("Flag 99310 visits.");
    expect(screen.getByText("Note how long each call lasted. · A note doesn't record it in a way Bodha can check")).toBeInTheDocument();
  });
});
