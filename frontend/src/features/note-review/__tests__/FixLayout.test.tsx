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

describe("To fix", () => {
  beforeEach(() => {
    vi.resetAllMocks();
    navigation.search = "tab=fix";
    vi.stubGlobal("requestAnimationFrame", () => 0);
  });

  it("lists what is missing in the server's order and Bodha's questions last, under one heading, each with its kind", () => {
    renderPanel(undefined, { fixes: [SIGNATURE, NECESSITY, GAP, SENT] });
    const section = screen.getByRole("region", { name: "Missing From Note" });
    expect(within(section).getByRole("heading", { level: 2 })).toHaveClass("text-heading-accent", "font-bold");
    const boxes = within(section).getAllByRole("checkbox").map((box) => box.getAttribute("aria-label"));
    expect(boxes).toEqual([
      "Include: Provider signature",
      "Include: Reason for Visit",
      `Include: ${GAP.text}`,
      `Include: ${SENT.text}`,
      "Include: Stage of the kidney disease",
    ]);
    expect(within(section).getByRole("button", { name: /^Provider signature/ })).toHaveTextContent("Required");
    expect(within(section).getByRole("button", { name: /^Reason for Visit/ })).toHaveTextContent("Medical Necessity");
  });

  it("shows nothing that is met: no Medical necessity, no MEAT and no education note for a condition the note supports", () => {
    renderPanel([EM, QUERY, TAUGHT], MET);
    expect(screen.queryByText("Seen for rising glucose.")).not.toBeInTheDocument();
    expect(screen.queryByText("Name the glucose trend you reviewed.")).not.toBeInTheDocument();
    expect(screen.queryByText("Type 2 diabetes with hyperglycemia")).not.toBeInTheDocument();
    expect(screen.getByText("1 of 1 included")).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "To Fix 1" })).toBeInTheDocument();
  });

  it("folds Notes, which holds the unmet conditions and Bodha's suggested plan", async () => {
    const UNMET = finding({ key: "dx:I10", code_before: "I10", title: "Hypertension", detail: { meat: "No plan for the pressure.", status: "unsupported" } });
    const user = renderPanel([EM, QUERY, TAUGHT, UNMET], MET);
    const toggle = screen.getByRole("button", { name: "Notes" });
    expect(toggle).toHaveAttribute("aria-expanded", "false");
    expect(screen.queryByText("No plan for the pressure.")).not.toBeInTheDocument();
    await user.click(toggle);
    const conditions = screen.getByRole("list", { name: "Notes" });
    expect(within(conditions).getAllByRole("listitem")).toHaveLength(1);
    expect(within(conditions).getByText("No plan for the pressure.")).toBeInTheDocument();
    expect(screen.getByRole("group", { name: "Suggested Assessment and Plan" })).toHaveTextContent("Written by Bodha");
  });

  it("shows the message as the provider reads it, with what is left out and what was asked already gone", async () => {
    const user = renderPanel(undefined, { fixes: [SIGNATURE, { ...GAP, left_out: true }, SENT] });
    await user.click(screen.getByRole("radio", { name: "Message" }));
    const section = screen.getByRole("region", { name: "Missing From Note" });
    expect(section).toHaveTextContent(noteDetail([]).note.provider.name);
    expect(within(section).getAllByRole("listitem").map((line) => line.textContent)).toEqual([SIGNATURE.text, "Stage of the kidney disease"]);
    expect(within(section).queryByRole("checkbox")).not.toBeInTheDocument();
    await user.click(screen.getByRole("radio", { name: "Items" }));
    expect(within(section).getAllByRole("checkbox")).toHaveLength(4);
  });

  it("puts the provider's code, the suggested code and the difference under the heading, with where the billed code came from", () => {
    renderPanel(undefined, { note: { ...noteDetail([]).note, billed_source: "note" } as never });
    const card = screen.getByRole("group", { name: "Visit Code" });
    expect(card).toHaveTextContent("Coded by Provider99215Read from the noteSuggested99213-$96.40 est.");
    expect(within(card).getByText("99215")).toHaveClass("text-bad-text");
    expect(within(card).getByText("99213")).toHaveClass("text-label");
  });

  it("leaves the visit code out when the note supports what was billed", () => {
    const kept = { ...EM, action: "keep" as const, code_after: "99215", amount_change: null };
    renderPanel([kept, QUERY], { note: { ...noteDetail([]).note, billed_source: "upload" } as never });
    expect(screen.queryByRole("group", { name: "Visit Code" })).not.toBeInTheDocument();
  });

  it("offers to add the billed code when neither the upload nor the note has one, and opens Billed codes on CDI", async () => {
    const history = { ...noteDetail([]).history, code_sets: [] };
    const user = renderPanel(undefined, { note: { ...noteDetail([]).note, billed_source: "none" } as never, history: history as never });
    expect(screen.queryByRole("group", { name: "Visit Code" })).not.toBeInTheDocument();
    expect(screen.getByText("No visit code on the upload or in the note")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Add billed code" }));
    expect(navigation.replace).toHaveBeenCalledWith("/notes/note-1?tab=cdi", { scroll: false });
  });
});
