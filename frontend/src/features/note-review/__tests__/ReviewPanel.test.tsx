import { screen, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { saveBilledCodes, saveDecisions } from "@/lib/api/notes";
import { noteDetail } from "./fixtures";
import { EM, SUSPECTED, currentTitle, renderPanel } from "./panelHarness";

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

  it("decides the suspected conditions on CDI, with Risk adjustment open", async () => {
    navigation.search = "tab=cdi";
    const user = renderPanel();
    expect(screen.getByRole("button", { name: /^Risk Adjustment/ })).toHaveAttribute("aria-expanded", "true");
    await user.keyboard("y");
    expect(saveDecisions).toHaveBeenLastCalledWith("note-1", { "hcc:18": "add" }, {}, null);
    expect(currentTitle()).toBeNull();
    await user.keyboard("k");
    expect(currentTitle()).toContain("Diabetes");
  });

  it("moves through the diagnoses documented and not billed on CDI before the suspected conditions", async () => {
    navigation.search = "tab=cdi";
    const added = { ...EM, kind: "diagnosis" as const, key: "dx:N18.30", action: "add" as const, code_before: null, code_after: "N18.30", choice: "add" as const, allowed: ["add", "skip"] as ("add" | "skip")[], departing_choices: [], title: "Chronic kidney disease" };
    const user = renderPanel([EM, added, SUSPECTED]);
    expect(currentTitle()).toContain("Chronic kidney disease");
    await user.keyboard("j");
    expect(currentTitle()).toContain("Diabetes");
    expect(screen.queryByRole("heading", { level: 2, name: "Changes" })).not.toBeInTheDocument();
  });

  it("keeps the visit level's change open under its heading on the overview, and leaves the documented diagnoses to CDI", () => {
    const added = { ...EM, kind: "diagnosis" as const, key: "dx:N18.30", action: "add" as const, code_before: null, code_after: "N18.30", choice: "add" as const, allowed: ["add", "skip"] as ("add" | "skip")[], departing_choices: [], title: "Chronic kidney disease" };
    renderPanel([EM, added]);
    const changes = screen.getByRole("heading", { level: 2, name: "Changes" });
    expect(changes.parentElement).toHaveTextContent("1 needs a decision");
    expect(within(changes.closest("section")!).queryByText("Chronic kidney disease")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /^Billed Codes/ })).not.toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "CDI, 1 needs a decision" })).toBeInTheDocument();
  });

  it("keeps a billed code Bodha would remove and the visit code the note states under Changes, with the visit level", () => {
    const removal = { ...EM, kind: "diagnosis" as const, key: "dx:E11.9", action: "remove" as const, code_before: "E11.9", code_after: null, amount_change: 0, title: "Type 2 diabetes without complications" };
    const noteCode = { ...EM, kind: "code_review" as const, key: "note_code", action: "review" as const, code_before: null, code_after: null, choice: "keep" as const, allowed: ["keep"] as "keep"[], departing_choices: [], amount_change: null, title: "Note documents 99214; claim bills 99213" };
    renderPanel([EM, removal, noteCode]);
    const heading = screen.getByRole("heading", { level: 2, name: "Changes" });
    const rows = heading.closest("section")!.querySelectorAll("[data-finding-key]");
    expect([...rows].map((row) => row.getAttribute("data-finding-key"))).toEqual(["em", "dx:E11.9", "note_code"]);
    expect(heading.parentElement).toHaveTextContent("2 need a decision");
  });

  it("shows the billed and supported codes open on CDI", () => {
    navigation.search = "tab=cdi";
    renderPanel();
    expect(screen.getByRole("button", { name: /^Billed Codes/ })).toHaveAttribute("aria-expanded", "true");
    expect(screen.getByRole("button", { name: /^Supported Codes/ })).toHaveAttribute("aria-expanded", "true");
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
    expect(saveDecisions).toHaveBeenCalledWith("note-1", { "dx:I10": "keep", "dx:E78.5": "keep" }, {}, null);
  });

  it("shows Accept all supported beside its row on CDI and marks the codes accepted", async () => {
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
    const field = screen.getByRole("textbox", { name: "Billed Codes" });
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
    expect(saveDecisions).toHaveBeenCalledWith("note-1", { em: "accept" }, {}, null);
  });
});
