import { screen, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { saveBilledCodes, saveDecisions } from "@/lib/api/notes";
import { noteDetail } from "./fixtures";
import { EM, currentTitle, renderPanel } from "./panelHarness";

const navigation = vi.hoisted(() => ({ search: "", replace: vi.fn() }));

vi.mock("next/navigation", () => ({
  useSearchParams: () => new URLSearchParams(navigation.search),
  usePathname: () => "/notes/note-1",
  useRouter: () => ({ replace: navigation.replace, push: vi.fn() }),
}));
vi.mock("@/lib/api/notes", () => ({ saveDecisions: vi.fn(), saveBilledCodes: vi.fn() }));
vi.mock("@/lib/api/defensibility", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/lib/api/defensibility")>()),
  getNoteDay: () => new Promise(() => {}),
}));

describe("the overview from the keyboard", () => {
  beforeEach(() => {
    vi.resetAllMocks();
    navigation.search = "";
    vi.stubGlobal("requestAnimationFrame", () => 0);
  });

  it("moves with J, K and the arrows, opens the section a finding sits in and decides the finding that holds the bar", async () => {
    const user = renderPanel();
    expect(currentTitle()).toContain("99215");
    expect(screen.queryByText("Diabetes")).not.toBeInTheDocument();
    await user.keyboard("j");
    expect(currentTitle()).toContain("Diabetes");
    expect(screen.getByRole("button", { name: /^Risk adjustment/ })).toHaveAttribute("aria-expanded", "true");
    await user.keyboard("y");
    expect(saveDecisions).toHaveBeenLastCalledWith("note-1", { "hcc:18": "add" }, {});
    expect(currentTitle()).toBeNull();
    await user.keyboard("k");
    expect(currentTitle()).toContain("Diabetes");
    await user.keyboard("{ArrowUp}");
    expect(currentTitle()).toContain("99215");
  });

  it("opens Changes by default while a change waits for a decision, and keeps the rest folded", () => {
    renderPanel();
    expect(screen.getByRole("button", { name: /^Changes/ })).toHaveAttribute("aria-expanded", "true");
    expect(screen.getByRole("button", { name: /^Changes/ })).toHaveTextContent("Needs decision");
    expect(screen.getByRole("button", { name: /^Visit level/ })).toHaveAttribute("aria-expanded", "false");
    expect(screen.getByRole("button", { name: /^Billed codes/ })).toHaveAttribute("aria-expanded", "false");
  });

  it("asks for a reason instead of saving when N turns down a proposed change", async () => {
    const user = renderPanel();
    await user.keyboard("n");
    expect(saveDecisions).not.toHaveBeenCalled();
    expect(screen.getByRole("group", { name: /Reason for/ })).toBeInTheDocument();
  });

  it("accepts every supported finding at once with Shift Y while their section stays folded", async () => {
    const user = renderPanel();
    expect(screen.getByRole("button", { name: /^Supported codes/ })).toHaveAttribute("aria-expanded", "false");
    expect(screen.getByRole("button", { name: /Accept all supported/ })).toBeInTheDocument();
    await user.keyboard("{Shift>}Y{/Shift}");
    expect(saveDecisions).toHaveBeenCalledWith("note-1", { "dx:I10": "keep", "dx:E78.5": "keep" }, {});
    expect(await screen.findByText("Accepted")).toBeInTheDocument();
  });

  it("opens the billed codes with E and saves with Enter once a reason is chosen", async () => {
    vi.mocked(saveBilledCodes).mockResolvedValue(noteDetail([]));
    const user = renderPanel();
    await user.keyboard("e");
    const field = screen.getByRole("textbox", { name: "Billed codes" });
    expect(field).toHaveFocus();
    await user.keyboard(", 99417{Enter}");
    expect(saveBilledCodes).not.toHaveBeenCalled();
    expect(screen.getByRole("radio", { name: /Documentation supports the billed code/ })).toHaveFocus();
    await user.keyboard("1{Enter}");
    expect(saveBilledCodes).toHaveBeenCalledWith("note-1", "99215, 99417", { reason: "documentation", note: null });
  });

  it("asks for a fresh decision on a finding compliance returned, even with the same choice", async () => {
    const user = renderPanel([{ ...EM, decide_again: true }]);
    const row = screen.getByText("Decide again").closest("li");
    expect(row && within(row).queryByRole("radio", { checked: true })).toBeNull();
    await user.keyboard("y");
    expect(saveDecisions).toHaveBeenCalledWith("note-1", { em: "accept" }, {});
  });
});
