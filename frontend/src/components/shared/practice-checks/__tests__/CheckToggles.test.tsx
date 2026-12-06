import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { CheckToggles } from "../CheckToggles";
import { lockedChecks } from "../checkList";

const CHECKS = { em: true, icd: true, cdi: false, audit: true, mips: false, hcc: false };
const TIERS = { em: "coding", icd: "coding", cdi: "complete", audit: "coding", mips: "complete", hcc: "complete" } as const;

describe("checks in a service tier", () => {
  it("locks every check the tier leaves out, naming the tier that includes it", () => {
    expect(lockedChecks({ ...CHECKS, cdi: true }, TIERS)).toEqual({ mips: "complete", hcc: "complete" });
    expect(lockedChecks(CHECKS, TIERS)).toEqual({ cdi: "complete", mips: "complete", hcc: "complete" });
    expect(lockedChecks({ em: true, icd: true, cdi: true, audit: true, mips: true, hcc: true }, TIERS)).toEqual({});
  });

  it("shows a locked check off and disabled with its tier, and the rest as usual", async () => {
    const onChange = vi.fn();
    const user = userEvent.setup();
    render(<CheckToggles checks={{ ...CHECKS, mips: true }} locked={{ mips: "complete" }} onChange={onChange} />);

    const locked = screen.getByRole("switch", { name: "Quality measures (MIPS), in the Complete tier" });
    expect(locked).toBeDisabled();
    expect(locked).toHaveAttribute("aria-checked", "false");
    expect(screen.getByText("Complete")).toBeInTheDocument();
    await user.click(locked);
    expect(onChange).not.toHaveBeenCalled();

    await user.click(screen.getByRole("switch", { name: "Feedback for providers" }));
    expect(onChange).toHaveBeenCalledWith("cdi", true);
  });
});
