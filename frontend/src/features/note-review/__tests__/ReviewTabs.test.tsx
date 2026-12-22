import { screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { chooseFix, saveDecisions } from "@/lib/api/notes";
import { finding } from "./fixtures";
import { QUERY, currentTitle, renderPanel } from "./panelHarness";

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

const GAP = { key: "gap-1", group: "specificity", text: "Anxiety without its type", finding_key: null, asked: false, left_out: false } as const;
const SENT = { key: "finding:0", group: "finding", text: "A medication is not addressed in the plan", finding_key: null, asked: true, left_out: false } as const;
const BILLED_QUESTION = finding({ kind: "diagnosis", key: "dx:E11.9", action: "ask", code_before: "E11.9", choice: "ask", allowed: ["ask", "keep"], title: "Type of the diabetes" });

describe("the To fix tab", () => {
  beforeEach(() => {
    vi.resetAllMocks();
    navigation.search = "tab=fix";
    vi.stubGlobal("requestAnimationFrame", () => 0);
  });

  it("leaves a question out by keyboard and counts what will be sent", async () => {
    const user = renderPanel();
    expect(screen.getByText("1 of 1 included")).toBeInTheDocument();
    expect(screen.getByRole("checkbox", { name: "Include: Stage of the kidney disease" })).toBeChecked();
    expect(currentTitle()).toContain("Stage of the kidney disease");
    await user.keyboard("n");
    expect(saveDecisions).toHaveBeenCalledWith("note-1", { "cdiq-1": "skip" }, {}, null);
    expect(currentTitle()).toBeNull();
    expect(await screen.findByText("0 of 1 included")).toBeInTheDocument();
  });

  it("leaves a question out by its checkbox", async () => {
    const user = renderPanel();
    await user.click(screen.getByRole("checkbox", { name: "Include: Stage of the kidney disease" }));
    expect(saveDecisions).toHaveBeenCalledWith("note-1", { "cdiq-1": "skip" }, {}, null);
  });

  it("lists the other items before the questions, marks what was already asked and keeps what is left out on the server, not in the address", async () => {
    const user = renderPanel(undefined, { fixes: [GAP, SENT] });
    const boxes = screen.getAllByRole("checkbox").map((box) => box.getAttribute("aria-label"));
    expect(boxes).toEqual([`Include: ${GAP.text}`, `Include: ${SENT.text}`, "Include: Stage of the kidney disease"]);
    expect(screen.getByText("3 of 3 included")).toBeInTheDocument();
    expect(screen.getByRole("checkbox", { name: `Include: ${SENT.text}` })).toBeDisabled();
    expect(screen.getByText("Asked")).toBeInTheDocument();
    await user.click(screen.getByRole("checkbox", { name: `Include: ${GAP.text}` }));
    expect(chooseFix).toHaveBeenCalledWith("note-1", "gap-1", true);
    expect(await screen.findByText("2 of 3 included")).toBeInTheDocument();
    expect(screen.getByRole("checkbox", { name: `Include: ${GAP.text}` })).not.toBeChecked();
    expect(navigation.replace).not.toHaveBeenCalled();
  });

  it("shows an item the server keeps left out unticked and leaves it out of the count", () => {
    renderPanel(undefined, { fixes: [{ ...GAP, left_out: true }] });
    expect(screen.getByRole("checkbox", { name: `Include: ${GAP.text}` })).not.toBeChecked();
    expect(screen.getByText("1 of 2 included")).toBeInTheDocument();
  });

  it("includes a question compliance sent back in one press, recording one decision", async () => {
    const user = renderPanel([{ ...QUERY, choice: "skip", decide_again: true }]);
    expect(screen.getByText("0 of 1 included")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Leave out: Stage of the kidney disease" })).toBeInTheDocument();
    await user.click(screen.getByRole("checkbox", { name: "Include: Stage of the kidney disease" }));
    expect(saveDecisions).toHaveBeenCalledTimes(1);
    expect(saveDecisions).toHaveBeenCalledWith("note-1", { "cdiq-1": "ask" }, {}, null);
    expect(await screen.findByText("1 of 1 included")).toBeInTheDocument();
    expect(screen.getByRole("checkbox", { name: "Include: Stage of the kidney disease" })).toBeChecked();
    expect(screen.queryByRole("button", { name: "Leave out: Stage of the kidney disease" })).not.toBeInTheDocument();
  });

  it("keeps the billed code's name on a billed diagnosis question left out, and moves on to the next question", async () => {
    const user = renderPanel([BILLED_QUESTION, QUERY]);
    expect(currentTitle()).toContain("Type of the diabetes");
    await user.click(screen.getByRole("checkbox", { name: "Include: Type of the diabetes" }));
    expect(saveDecisions).toHaveBeenCalledWith("note-1", { "dx:E11.9": "keep" }, {}, null);
    expect(await screen.findByText("Keep E11.9")).toBeInTheDocument();
    expect(currentTitle()).toContain("Stage of the kidney disease");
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
