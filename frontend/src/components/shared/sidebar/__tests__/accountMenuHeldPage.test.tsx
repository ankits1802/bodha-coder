import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { CODER } from "@/features/queue/__tests__/fixtures";
import { switchPractice } from "@/lib/api/auth";
import type { User } from "@/lib/api/types";
import { signOut } from "@/lib/session/signOut";
import { holdPage } from "../../leave-guard/leaveGuard";
import { AccountMenu } from "../AccountMenu";

vi.mock("next/navigation", () => ({ useRouter: () => ({ push: vi.fn() }) }));
vi.mock("@/lib/api/auth", () => ({ leavePractice: vi.fn(), switchPractice: vi.fn(), NEW_PRACTICE_PATH: "/practices/new" }));
vi.mock("@/lib/api/client", () => ({ refreshSession: vi.fn() }));
vi.mock("@/lib/session/signOut", () => ({ signOut: vi.fn() }));
vi.mock("@/lib/session/practiceEntry", () => ({ enterPractice: vi.fn() }));

const TWO: User = {
  ...CODER,
  practices: [
    { id: "practice-1", name: "Lakeside Primary Care", role: "coder" },
    { id: "practice-2", name: "Riverbend Clinic", role: "biller" },
  ],
};
const MENU = "Priya Nair, Coder";

describe("the account menu while the page is held", () => {
  it("asks before a switch or a sign out while the page is held, and stays when told to", async () => {
    const ask = vi.spyOn(window, "confirm").mockReturnValue(false);
    const letGo = vi.fn();
    const release = holdPage("Leave?", letGo);
    const events = userEvent.setup();
    render(<AccountMenu user={TWO} collapsed={false} onNavigate={vi.fn()} />);
    await events.click(screen.getByRole("button", { name: MENU }));
    await events.click(screen.getByRole("menuitemradio", { name: "Riverbend Clinic · Biller" }));
    await events.click(screen.getByRole("button", { name: MENU }));
    await events.click(screen.getByRole("menuitem", { name: "Sign out" }));
    expect(switchPractice).not.toHaveBeenCalled();
    expect(signOut).not.toHaveBeenCalled();
    expect(letGo).not.toHaveBeenCalled();

    ask.mockReturnValue(true);
    await events.click(screen.getByRole("button", { name: MENU }));
    await events.click(screen.getByRole("menuitem", { name: "Sign out" }));
    expect(letGo).toHaveBeenCalledTimes(1);
    expect(signOut).toHaveBeenCalledTimes(1);
    release();
  });
});
