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
vi.mock("@/lib/api/notes", () => ({ saveDecisions: vi.fn(), saveBilledCodes: vi.fn(), chooseFix: vi.fn() }));
vi.mock("@/lib/api/defensibility", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/lib/api/defensibility")>()),
  getNoteDay: () => new Promise(() => {}),
}));

describe("the review tabs from the keyboard", () => {
  beforeEach(() => {
    vi.resetAllMocks();
    navigation.search = "";
    vi.stubGlobal("requestAnimationFrame", () => 0);
  });

  it("moves through the overview's changes with J, K and the arrows, then past the last to Approve", async () => {
    const user = renderPanel();
    expect(currentTitle()).toContain("99215");
    expect(screen.queryByText("Diabetes")).not.toBeInTheDocument();
    await user.keyboard("j");
    expect(currentTitle()).toBeNull();
    await user.keyboard("{ArrowUp}");
    expect(currentTitle()).toContain("99215");
  });

  it("decides the suspected conditions on CDI, opening Risk adjustment as the bar reaches it", async () => {
    navigation.search = "tab=cdi";
    const user = renderPanel();
    expect(screen.getByRole("button", { name: /^Risk adjustment/ })).toHaveAttribute("aria-expanded", "false");
    await user.keyboard("y");
    expect(saveDecisions).toHaveBeenLastCalledWith("note-1", { "hcc:18": "add" }, {});
    expect(screen.getByRole("button", { name: /^Risk adjustment/ })).toHaveAttribute("aria-expanded", "true");
    expect(currentTitle()).toBeNull();
    await user.keyboard("k");
    expect(currentTitle()).toContain("Diabetes");
  });

  it("opens Changes on the overview while a change waits for a decision, and folds the moved rows on CDI", () => {
    renderPanel();
    expect(screen.getByRole("button", { name: /^Changes/ })).toHaveAttribute("aria-expanded", "true");
    expect(screen.getByRole("button", { name: /^Changes/ })).toHaveTextContent("Needs decision");
    expect(screen.queryByRole("button", { name: /^Billed codes/ })).not.toBeInTheDocument();
  });

  it("keeps the billed and supported codes folded on CDI", () => {
    navigation.search = "tab=cdi";
    renderPanel();
    expect(screen.getByRole("button", { name: /^Billed codes/ })).toHaveAttribute("aria-expanded", "false");
    expect(screen.getByRole("button", { name: /^Supported codes/ })).toHaveAttribute("aria-expanded", "false");
  });

  it("asks for a reason instead of saving when N turns down a proposed change", async () => {
    const user = renderPanel();
    await user.keyboard("n");
    expect(saveDecisions).not.toHaveBeenCalled();
    expect(screen.getByRole("group", { name: /Reason for/ })).toBeInTheDocument();
  });

  it("accepts every supported finding at once with Shift Y from any tab", async () => {
    const user = renderPanel();
    await user.keyboard("{Shift>}Y{/Shift}");
    expect(saveDecisions).toHaveBeenCalledWith("note-1", { "dx:I10": "keep", "dx:E78.5": "keep" }, {});
  });

  it("shows Accept all supported beside the folded row on CDI and marks the codes accepted", async () => {
    navigation.search = "tab=cdi";
    const user = renderPanel();
    await user.click(screen.getByRole("button", { name: /Accept all supported/ }));
    expect(await screen.findByText("Accepted")).toBeInTheDocument();
  });

  it("opens CDI from the overview when E edits the billed codes", async () => {
    const user = renderPanel();
    await user.keyboard("e");
    expect(navigation.replace).toHaveBeenCalledWith("/notes/note-1?tab=cdi", { scroll: false });
  });

  it("opens the billed codes with E and saves with Enter once a reason is chosen", async () => {
    navigation.search = "tab=cdi";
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
