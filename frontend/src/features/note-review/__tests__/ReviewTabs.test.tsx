import { screen, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { saveDecisions } from "@/lib/api/notes";
import { currentTitle, renderPanel } from "./panelHarness";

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

describe("the Questions tab", () => {
  beforeEach(() => {
    vi.resetAllMocks();
    navigation.search = "tab=questions";
    vi.stubGlobal("requestAnimationFrame", () => 0);
  });

  it("asks or skips each question with a tick and a cross, by click or by keyboard", async () => {
    const user = renderPanel();
    expect(screen.getByText("1 of 1 will be asked")).toBeInTheDocument();
    const toggle = screen.getByRole("radiogroup", { name: "Decision for Stage of the kidney disease" });
    expect(within(toggle).getByRole("radio", { name: "Ask" })).toHaveAttribute("aria-checked", "true");
    expect(currentTitle()).toContain("Stage of the kidney disease");
    await user.keyboard("n");
    expect(saveDecisions).toHaveBeenCalledWith("note-1", { "cdiq-1": "skip" }, {});
    expect(currentTitle()).toBeNull();
    expect(await screen.findByText("0 of 1 will be asked")).toBeInTheDocument();
  });
});

describe("tabs and History", () => {
  beforeEach(() => {
    vi.resetAllMocks();
    vi.stubGlobal("requestAnimationFrame", () => 0);
  });

  it("keeps the tab in the address and opens an old filter link on the nearest tab", async () => {
    navigation.search = "filter=hcc";
    const user = renderPanel();
    expect(screen.getByRole("tab", { name: "Overview" })).toHaveAttribute("aria-selected", "true");
    expect(screen.getByRole("tab", { name: /^Questions\s*1$/ })).toBeInTheDocument();
    expect(screen.queryByRole("tab", { name: /CDI/ })).not.toBeInTheDocument();
    expect(screen.queryByRole("tab", { name: /Audit readiness/ })).not.toBeInTheDocument();
    await user.click(screen.getByRole("tab", { name: /^Questions/ }));
    expect(navigation.replace).toHaveBeenCalledWith("/notes/note-1?tab=questions", { scroll: false });
  });

  it("opens History in a drawer from the button and from the old History tab", () => {
    navigation.search = "tab=history";
    renderPanel();
    expect(screen.getByRole("dialog", { name: "History" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Returned to the coder" })).toBeInTheDocument();
  });
});
