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

const GAP = { key: "gap-1", group: "specificity", text: "Anxiety without its type", finding_key: null, asked: false, left_out: false } as const;
const SENT = { key: "finding:0", group: "finding", text: "A medication is not addressed in the plan", finding_key: null, asked: true, left_out: false } as const;
const SIGNATURE = { key: "required:Provider signature", group: "missing", text: "Please document the provider signature if it applies to this visit.", finding_key: null, asked: false, left_out: false } as const;
const NECESSITY = { key: "necessity", group: "necessity", text: "Please document the reason for this visit.", finding_key: null, asked: false, left_out: false } as const;
const TAUGHT = finding({ key: "dx:E11.65", code_before: "E11.65", title: "Type 2 diabetes with hyperglycemia", detail: { meat: "Name the glucose trend you reviewed.", status: "supported" } });
const PLAN = "1. Type 2 diabetes: fasting glucose [value] today.";
const MET = { analysis: { status: "succeeded", cdi: { refinedAssessmentPlan: PLAN }, audit: { cmsCDICompliance: [{ standard: "Medical necessity", compliant: true, note: "Seen for rising glucose." }] } } } as never;

describe("To fix in the order the provider reads it", () => {
  beforeEach(() => {
    vi.resetAllMocks();
    navigation.search = "tab=fix";
    vi.stubGlobal("requestAnimationFrame", () => 0);
  });

  it("lists what is missing from the note first and Bodha's questions last, and leaves out a section with nothing in it", () => {
    renderPanel(undefined, { fixes: [SENT, GAP, SIGNATURE, NECESSITY] });
    const titles = screen.getAllByRole("heading", { level: 3 }).map((heading) => heading.textContent);
    expect(titles).toEqual(["Missing from the note 1", "Medical necessity 1", "Specificity 1", "Findings 1", "Questions 1"]);
    for (const name of ["Missing from the note", "Questions"]) {
      const section = screen.getByRole("region", { name });
      expect(within(section).getByRole("button", { name: new RegExp(`^${name}`) })).toHaveAttribute("aria-expanded", "true");
    }
  });

  it("says Medical necessity is met with nothing under it, and gives the provider the education notes and Bodha's suggested plan before the questions", () => {
    renderPanel([EM, QUERY, TAUGHT], MET);
    const titles = screen.getAllByRole("heading", { level: 3 }).map((heading) => heading.textContent);
    expect(titles).toEqual(["Medical necessity Met", "Notes for the provider 1 condition", "Questions 1"]);
    expect(screen.getByText("Seen for rising glucose.")).toBeInTheDocument();
    const notes = screen.getByRole("region", { name: "Notes for the provider" });
    expect(within(notes).getByText("Name the glucose trend you reviewed.")).toBeInTheDocument();
    const plan = within(notes).getByRole("group", { name: "Suggested assessment and plan" });
    expect(plan).toHaveTextContent("Written by Bodha");
    expect(screen.getByText("1 of 1 included")).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "To fix 1" })).toBeInTheDocument();
  });

  it("opens Questions with MEAT for each condition, as CDI shows it, above Bodha's questions", () => {
    const UNMET = finding({ key: "dx:I10", code_before: "I10", title: "Hypertension", detail: { meat: "No plan for the pressure.", status: "unsupported" } });
    renderPanel([EM, QUERY, TAUGHT, UNMET], MET);
    const questions = screen.getByRole("region", { name: "Questions" });
    const meat = within(questions).getByRole("list", { name: "Monitor, evaluate, assess and treat for each condition" });
    const conditions = within(meat).getAllByRole("listitem").map((row) => row.textContent ?? "");
    expect(conditions).toHaveLength(2);
    expect(conditions[0]).toContain("Type 2 diabetes with hyperglycemia");
    expect(conditions[0]).toContain("Met");
    expect(conditions[1]).toContain("Hypertension");
    expect(conditions[1]).toContain("Not met");
    expect(within(questions).getByRole("heading", { level: 4, name: "MEAT" })).toBeInTheDocument();
    const order = [meat, within(questions).getAllByRole("list").at(-1)];
    expect(order[0]?.compareDocumentPosition(order[1] as Node) ?? 0).toBe(Node.DOCUMENT_POSITION_FOLLOWING);
  });

  it("puts the provider's code, the suggested code and the difference beside the heading, with where the billed code came from", () => {
    renderPanel(undefined, { note: { ...noteDetail([]).note, billed_source: "note" } as never });
    const card = screen.getByRole("group", { name: "Visit code" });
    expect(card).toHaveTextContent("Coded by provider99215Read from the noteSuggested99213-$96.40 est.");
    expect(within(card).getByText("99215")).toHaveClass("text-bad-text");
    expect(within(card).getByText("99213")).toHaveClass("text-label");
  });

  it("shows the provider's code in the label colour when the note supports it", () => {
    const kept = { ...EM, action: "keep" as const, code_after: "99215", amount_change: null };
    renderPanel([kept, QUERY], { note: { ...noteDetail([]).note, billed_source: "upload" } as never });
    const card = screen.getByRole("group", { name: "Visit code" });
    expect(card).toHaveTextContent("Coded by provider99215From the uploadSuggested99215");
    expect(within(card).getAllByText("99215")[0]).toHaveClass("text-label");
  });

  it("offers to add the billed code when neither the upload nor the note has one, and opens Billed codes on CDI", async () => {
    const history = { ...noteDetail([]).history, code_sets: [] };
    const user = renderPanel(undefined, { note: { ...noteDetail([]).note, billed_source: "none" } as never, history: history as never });
    expect(screen.queryByRole("group", { name: "Visit code" })).not.toBeInTheDocument();
    expect(screen.getByText("No visit code on the upload or in the note")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Add billed code" }));
    expect(navigation.replace).toHaveBeenCalledWith("/notes/note-1?tab=cdi", { scroll: false });
  });
});
