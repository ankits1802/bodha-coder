import { screen, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { noteDetail } from "./fixtures";
import { EM, renderPanel } from "./panelHarness";
import { DOCUMENTED, NOTE_CODE, REMOVAL, UNCONFIRMED } from "./reviewSet";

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

const DECIDED_LEVEL = { ...EM, decided: true };
const LEVEL = { ...EM, title: "Visit level 99215 to 99213" };

describe("changes left at Bodha's default, from the overview", () => {
  beforeEach(() => {
    vi.resetAllMocks();
    navigation.search = "";
    vi.stubGlobal("requestAnimationFrame", (callback: FrameRequestCallback) => {
      callback(0);
      return 0;
    });
    Element.prototype.scrollIntoView = vi.fn();
  });

  it("lists a change to a billed code and a documented code left at Bodha's default, so neither is approved unseen", async () => {
    const user = renderPanel([LEVEL, REMOVAL, NOTE_CODE, DOCUMENTED]);
    const card = screen.getByRole("region", { name: "Needs a decision" });
    expect(within(card).getAllByRole("button").map((button) => button.textContent)).toEqual([
      "Visit level 99215 to 99213 · Changes",
      "Type 2 diabetes without complications · Changes",
      "Essential hypertension · CDI · Documented, not billed",
    ]);
    expect(screen.getByRole("tab", { name: "Overview, 2 need a decision" })).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "CDI, 1 needs a decision" })).toBeInTheDocument();
    const changes = screen.getByRole("heading", { level: 2, name: "Changes" }).closest("section")!;
    expect([...changes.querySelectorAll("[data-finding-key]")].map((row) => row.getAttribute("data-finding-key"))).toEqual(["em", "dx:E11.9", "note_code"]);
    await user.click(within(card).getByRole("button", { name: "Type 2 diabetes without complications · Changes" }));
    const decision = screen.getByRole("radiogroup", { name: "Decision for Type 2 diabetes without complications" });
    expect(within(decision).getAllByRole("radio")[0]).toHaveFocus();
    expect(navigation.replace).not.toHaveBeenCalled();
  });

  it("sends a billed code nobody confirmed to Billed codes on CDI, the only place that clears it", async () => {
    const user = renderPanel([DECIDED_LEVEL, { ...UNCONFIRMED, title: "R69 not confirmed" }]);
    const card = screen.getByRole("region", { name: "Needs a decision" });
    expect(within(card).getAllByRole("button").map((button) => button.textContent)).toEqual(["R69 not confirmed · CDI · Billed codes"]);
    expect(screen.getByRole("tab", { name: "Overview" })).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "CDI, 1 needs a decision" })).toBeInTheDocument();
    await user.click(within(card).getByRole("button", { name: "R69 not confirmed · CDI · Billed codes" }));
    expect(navigation.replace).toHaveBeenCalledWith("/notes/note-1?tab=cdi", { scroll: false });
  });

  it("asks for nothing on a note already approved, where the defaults stand", () => {
    renderPanel([EM, REMOVAL, DOCUMENTED], { note: { ...noteDetail([]).note, status: "approved" } });
    expect(screen.queryByRole("region", { name: "Needs a decision" })).not.toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "Overview" })).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "CDI" })).toBeInTheDocument();
  });
});
