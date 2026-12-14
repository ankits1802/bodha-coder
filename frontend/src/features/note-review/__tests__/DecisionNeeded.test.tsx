import { act, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { ReviewTab } from "../reviewView";
import { ANCHOR_SETTLE_MS } from "../useAnchor";
import { useReveal } from "../useReveal";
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
    const user = renderPanel([EM, CLONED], WITH_COMPLIANCE);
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

  it("opens an old Audit readiness link on the overview, scrolls to its section and again once the page settles", () => {
    vi.useFakeTimers({ toFake: ["setTimeout", "clearTimeout"] });
    try {
      navigation.search = "tab=audit";
      renderPanel([EM, CLONED]);
      const section = document.getElementById("audit-readiness") as HTMLElement;
      expect(screen.getByRole("tab", { name: "Overview" })).toHaveAttribute("aria-selected", "true");
      expect(section.scrollIntoView).toHaveBeenCalledWith({ block: "start", behavior: "auto" });
      expect(navigation.replace).not.toHaveBeenCalled();
      act(() => {
        vi.advanceTimersByTime(ANCHOR_SETTLE_MS);
      });
      expect(vi.mocked(section.scrollIntoView).mock.calls.filter(([options]) => (options as ScrollIntoViewOptions).block === "start")).toHaveLength(2);
      expect(navigation.replace).toHaveBeenCalledWith("/notes/note-1", { scroll: false });
    } finally {
      vi.useRealTimers();
    }
  });

  it("shows nothing when no item holds approval", () => {
    renderPanel();
    expect(screen.queryByRole("region", { name: "Needs a decision" })).not.toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "Overview" })).toBeInTheDocument();
  });
});

function RevealHarness() {
  const [tab, setTab] = useState<ReviewTab>("overview");
  const reveal = useReveal(tab, vi.fn());
  return (
    <>
      <button type="button" onClick={() => reveal({ key: "cdiq-1", tab: "fix", section: "to-fix:questions" })}>
        Reveal
      </button>
      <button type="button" onClick={() => setTab("fix")}>
        To fix
      </button>
      {tab === "fix" ? <div data-finding-key="cdiq-1">Stage of the kidney disease</div> : null}
    </>
  );
}

describe("revealing an item on another tab", () => {
  beforeEach(runFrames);

  it("waits until the tab is shown before it focuses the item", async () => {
    const user = userEvent.setup();
    render(<RevealHarness />);
    await user.click(screen.getByRole("button", { name: "Reveal" }));
    expect(screen.getByRole("button", { name: "Reveal" })).toHaveFocus();
    await user.click(screen.getByRole("button", { name: "To fix" }));
    expect(screen.getByText("Stage of the kidney disease")).toHaveFocus();
  });
});
