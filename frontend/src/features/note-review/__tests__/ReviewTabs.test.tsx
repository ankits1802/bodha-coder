import { screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { saveDecisions } from "@/lib/api/notes";
import { QUERY, currentTitle, renderPanel } from "./panelHarness";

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

const GAP = { key: "gap-1", group: "specificity", text: "Anxiety without its type", finding_key: null, asked: false } as const;
const SENT = { key: "finding:0", group: "finding", text: "A medication is not addressed in the plan", finding_key: null, asked: true } as const;

describe("the To fix tab", () => {
  beforeEach(() => {
    vi.resetAllMocks();
    navigation.search = "tab=fix";
    vi.stubGlobal("requestAnimationFrame", () => 0);
  });

  it("leaves a question out by keyboard and counts what will be sent", async () => {
    const user = renderPanel();
    expect(screen.getByText("1 of 1 included")).toBeInTheDocument();
    const leave = screen.getByRole("button", { name: "Leave out: Stage of the kidney disease" });
    expect(leave).toHaveAttribute("aria-pressed", "false");
    expect(currentTitle()).toContain("Stage of the kidney disease");
    await user.keyboard("n");
    expect(saveDecisions).toHaveBeenCalledWith("note-1", { "cdiq-1": "skip" }, {});
    expect(currentTitle()).toBeNull();
    expect(await screen.findByText("0 of 1 included")).toBeInTheDocument();
  });

  it("leaves a question out by its quiet toggle, never by a required choice", async () => {
    const user = renderPanel();
    await user.click(screen.getByRole("button", { name: "Leave out: Stage of the kidney disease" }));
    expect(saveDecisions).toHaveBeenCalledWith("note-1", { "cdiq-1": "skip" }, {});
  });

  it("groups the other items, marks what was already asked and keeps what is left out in the address", async () => {
    const user = renderPanel(undefined, { fixes: [GAP, SENT] });
    expect(screen.getByRole("heading", { name: "Specificity" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Findings in the note" })).toBeInTheDocument();
    expect(screen.getByText("2 of 3 included")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: `Leave out: ${SENT.text}` })).not.toBeInTheDocument();
    expect(screen.getByText("Asked")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: `Leave out: ${GAP.text}` }));
    expect(navigation.replace).toHaveBeenCalledWith("/notes/note-1?tab=fix&leave=gap-1", { scroll: false });
  });

  it("shows an item left out as pressed and leaves it out of the count", () => {
    navigation.search = "tab=fix&leave=gap-1";
    renderPanel(undefined, { fixes: [GAP] });
    expect(screen.getByRole("button", { name: `Leave out: ${GAP.text}` })).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByText("1 of 2 included")).toBeInTheDocument();
  });

  it("shows a question compliance sent back as undecided, neither included nor left out", () => {
    renderPanel([{ ...QUERY, choice: "skip", decide_again: true }]);
    expect(screen.getByRole("button", { name: "Leave out: Stage of the kidney disease" })).toHaveAttribute("aria-pressed", "false");
    expect(screen.getByText("0 of 1 included")).toBeInTheDocument();
  });

  it("opens an old Questions link on To fix", () => {
    navigation.search = "tab=questions";
    renderPanel();
    expect(screen.getByRole("tab", { name: "To fix 1" })).toHaveAttribute("aria-selected", "true");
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
    expect(screen.getByRole("tab", { name: "CDI" })).toHaveAttribute("aria-selected", "true");
    expect(screen.getByRole("tab", { name: "To fix 1" })).toBeInTheDocument();
    expect(screen.queryByRole("tab", { name: /Audit readiness/ })).not.toBeInTheDocument();
    await user.click(screen.getByRole("tab", { name: /^To fix/ }));
    expect(navigation.replace).toHaveBeenCalledWith("/notes/note-1?tab=fix", { scroll: false });
  });

  it("opens History in a drawer from the button and from the old History tab", () => {
    navigation.search = "tab=history";
    renderPanel();
    expect(screen.getByRole("dialog", { name: "History" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Returned to the coder" })).toBeInTheDocument();
  });
});
