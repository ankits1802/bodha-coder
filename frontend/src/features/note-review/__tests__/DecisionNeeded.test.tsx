import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { ReviewTab } from "../reviewView";
import { useReveal } from "../useReveal";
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

  it("opens the row in the details that holds an item and focuses its decision", async () => {
    const user = renderPanel([RETURNED_LEVEL, RETURNED_QUESTION]);
    const changes = screen.getByRole("button", { name: /^Changes/ });
    await user.click(changes);
    expect(changes).toHaveAttribute("aria-expanded", "false");
    await user.click(screen.getByRole("button", { name: "Visit level 99215 to 99213 · Changes" }));
    expect(changes).toHaveAttribute("aria-expanded", "true");
    const decision = screen.getByRole("radiogroup", { name: "Decision for Visit level 99215 to 99213" });
    expect(within(decision).getAllByRole("radio")[0]).toHaveFocus();
    expect(navigation.replace).not.toHaveBeenCalled();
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
      <button type="button" onClick={() => reveal({ key: "risk-1", tab: "audit", section: "risk-1" })}>
        Reveal
      </button>
      <button type="button" onClick={() => setTab("audit")}>
        Audit
      </button>
      {tab === "audit" ? <div data-finding-key="risk-1">Cloned exam</div> : null}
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
    await user.click(screen.getByRole("button", { name: "Audit" }));
    expect(screen.getByText("Cloned exam")).toHaveFocus();
  });
});
