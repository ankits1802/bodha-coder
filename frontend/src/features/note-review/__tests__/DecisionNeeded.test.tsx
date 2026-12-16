import { screen, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { finding, noteDetail } from "./fixtures";
import { EM, QUERY, renderPanel } from "./panelHarness";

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

const RETURNED_LEVEL = { ...EM, title: "Visit level 99215 to 99213", decide_again: true };
const RETURNED_QUESTION = { ...QUERY, decide_again: true };
const CLONED = finding({ kind: "audit_risk", key: "risk-1", action: "info", code_before: null, severity: "Critical", title: "Cloned exam" });
const RETURNED_DIAGNOSIS = finding({ key: "dx:E11.65", action: "add", code_before: null, code_after: "E11.65", choice: "add", allowed: ["add", "skip"], title: "Diabetes with hyperglycemia", decide_again: true });
const WITH_COMPLIANCE = { note: { ...noteDetail([]).note, lane: "compliance" } } as never;
const DECIDED_LEVEL = { ...EM, decided: true };
const ROS = "Is the review of systems missing or not documented system by system?";
const SOURCE = "Look for system wise ROS and physical exam";
const FLAGGED_ROS = { id: "ros", kind: "custom", params: { question: ROS, codes: [] }, source: SOURCE, status: "flagged", quote: null } as const;
const MET_EXAM = { ...FLAGGED_ROS, id: "exam", params: { question: "Is the physical exam missing or not documented system by system?", codes: [] }, status: "met" } as const;
const RULES = [MET_EXAM, FLAGGED_ROS] as never;
const WITH_RULES = { rules: RULES };

function runFrames(): void {
  vi.stubGlobal("requestAnimationFrame", (callback: FrameRequestCallback) => {
    callback(0);
    return 0;
  });
  Element.prototype.scrollIntoView = vi.fn();
}

describe("what needs a decision, from the overview", () => {
  beforeEach(() => {
    vi.resetAllMocks();
    navigation.search = "";
    runFrames();
  });

  it("lists every item that holds approval with where it lives, and marks the tabs that hold one", () => {
    renderPanel([RETURNED_LEVEL, RETURNED_QUESTION]);
    const card = screen.getByRole("region", { name: "Needs a decision" });
    expect(within(card).getAllByRole("button").map((button) => button.textContent)).toEqual([
      "Visit level 99215 to 99213 · Changes",
      "Stage of the kidney disease · To fix",
    ]);
    expect(within(card).getByRole("button", { name: "Stage of the kidney disease · To fix" })).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "Overview, 1 needs a decision" })).toHaveAttribute("aria-selected", "true");
    expect(screen.getByRole("tab", { name: "To fix 1, 1 needs a decision" })).toBeInTheDocument();
  });

  it("opens the tab that holds an item", async () => {
    const user = renderPanel([RETURNED_LEVEL, RETURNED_QUESTION]);
    await user.click(screen.getByRole("button", { name: "Stage of the kidney disease · To fix" }));
    expect(navigation.replace).toHaveBeenCalledWith("/notes/note-1?tab=fix", { scroll: false });
  });

  it("focuses the decision of an item in the changes, which stay open under their heading", async () => {
    const user = renderPanel([RETURNED_LEVEL, RETURNED_QUESTION]);
    expect(screen.getByRole("heading", { level: 2, name: "Changes" })).toHaveClass("text-heading-accent");
    await user.click(screen.getByRole("button", { name: "Visit level 99215 to 99213 · Changes" }));
    const decision = screen.getByRole("radiogroup", { name: "Decision for Visit level 99215 to 99213" });
    expect(within(decision).getAllByRole("radio")[0]).toHaveFocus();
    expect(navigation.replace).not.toHaveBeenCalled();
  });

  it("scrolls to a critical risk in Audit readiness, below on the overview, opens it and focuses it without leaving the tab", async () => {
    const user = renderPanel([DECIDED_LEVEL, CLONED], WITH_COMPLIANCE);
    const card = screen.getByRole("region", { name: "Needs a decision" });
    await user.click(within(card).getByRole("button", { name: "Cloned exam · Audit readiness, below" }));
    const section = document.getElementById("audit-readiness") as HTMLElement;
    const row = within(section).getByRole("button", { name: /^Cloned exam/ });
    expect(row).toHaveAttribute("aria-expanded", "true");
    expect(row.closest("[data-finding-key]")).toHaveFocus();
    expect(screen.getByRole("tab", { name: "Overview, 1 needs a decision" })).toHaveAttribute("aria-selected", "true");
    expect(navigation.replace).not.toHaveBeenCalled();
  });

  it("sends a diagnosis documented and not billed to CDI, where its decision now lives", async () => {
    const user = renderPanel([EM, RETURNED_DIAGNOSIS]);
    expect(screen.getByRole("tab", { name: "CDI, 1 needs a decision" })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Diabetes with hyperglycemia · CDI · Documented, not billed" }));
    expect(navigation.replace).toHaveBeenCalledWith("/notes/note-1?tab=cdi", { scroll: false });
  });

  it("opens an Audit readiness link on its own tab, where the critical risk can be decided too", () => {
    navigation.search = "tab=audit";
    renderPanel([EM, CLONED], WITH_COMPLIANCE);
    expect(screen.getByRole("tab", { name: /^Audit readiness/ })).toHaveAttribute("aria-selected", "true");
    const panel = screen.getByRole("tabpanel");
    expect(within(panel).getByRole("button", { name: /^Cloned exam/ })).toBeInTheDocument();
    expect(navigation.replace).not.toHaveBeenCalled();
  });

  it("lists a flagged rule after what holds approval, without holding approval or marking a tab", () => {
    renderPanel([RETURNED_LEVEL], WITH_RULES);
    const card = screen.getByRole("region", { name: "Needs a decision" });
    expect(within(card).getAllByRole("button").map((button) => button.textContent)).toEqual(["Visit level 99215 to 99213 · Changes", `${ROS} Flagged`]);
    expect(within(card).getByText("Flagged").querySelector("[aria-hidden='true']")).toHaveClass("bg-bad");
    expect(screen.getByRole("tab", { name: "Overview, 1 needs a decision" })).toBeInTheDocument();
  });

  it("shows the card for flagged rules alone, and a click scrolls to the Rules section and focuses it", async () => {
    const user = renderPanel([DECIDED_LEVEL, QUERY], WITH_RULES);
    expect(screen.getByRole("tab", { name: "Overview" })).toBeInTheDocument();
    const card = screen.getByRole("region", { name: "Needs a decision" });
    await user.click(within(card).getByRole("button", { name: `${ROS} Flagged` }));
    const section = screen.getByRole("region", { name: "Rules" });
    expect(section).toHaveFocus();
    expect(section.scrollIntoView).toHaveBeenCalled();
    expect(navigation.replace).not.toHaveBeenCalled();
  });

  it("puts the Rules section on the overview just before Audit readiness", () => {
    renderPanel([DECIDED_LEVEL, CLONED], { note: { ...noteDetail([]).note, lane: "compliance" }, rules: RULES });
    const rules = screen.getByRole("region", { name: "Rules" });
    const readiness = document.getElementById("audit-readiness") as HTMLElement;
    expect(rules.compareDocumentPosition(readiness) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(rules.nextElementSibling).toBe(readiness);
  });

  it("shows nothing when every change is decided and no item holds approval", () => {
    renderPanel([DECIDED_LEVEL, QUERY]);
    expect(screen.queryByRole("region", { name: "Needs a decision" })).not.toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "Overview" })).toBeInTheDocument();
  });
});
