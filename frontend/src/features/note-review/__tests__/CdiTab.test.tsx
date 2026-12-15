import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import type { NoteDetail } from "@/lib/api/types";
import { CdiTab } from "../components/CdiTab";
import { reviewPermissions } from "../permissions";
import { reviewGroups } from "../reviewList";
import type { ReviewTabProps } from "../tabProps";
import { DIABETES, GAP, LINK, LIPIDS, NECESSITY_MET, analysis } from "./cdiFixtures";
import { finding, noteDetail } from "./fixtures";

vi.mock("@/lib/api/defensibility", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/lib/api/defensibility")>()),
  getNoteDay: () => new Promise(() => {}),
}));
vi.mock("@/lib/api/claimChecks", () => ({ getClaimChecks: () => new Promise(() => {}) }));

function renderCdi(detail: NoteDetail) {
  const props = {
    detail,
    groups: reviewGroups(detail),
    permissions: reviewPermissions("coder", detail),
    decision: { editable: false, savingKey: null, currentKey: null, onChoose: vi.fn(), onPicked: vi.fn() },
    questions: { onAsk: null, requests: {} },
    billed: { editing: false, onEditing: vi.fn(), onSaved: vi.fn() },
    supported: { toAccept: [], onAcceptAll: null, pending: false },
    onFocusFinding: vi.fn(),
    onReveal: vi.fn(),
    onReplace: vi.fn(),
    onTab: vi.fn(),
    fixes: { savingKey: null, error: null, toggle: vi.fn() },
  } as unknown as ReviewTabProps;
  render(<CdiTab {...props} />);
  return userEvent.setup();
}

describe("the CDI tab", () => {
  it("leads with medical necessity and the CDI score, then MEAT per condition and the specificity gaps", async () => {
    const user = renderCdi(noteDetail([DIABETES, LIPIDS, GAP], analysis([NECESSITY_MET], [LINK], 92)));
    expect(screen.getByRole("heading", { name: "Medical necessity" })).toHaveClass("text-heading-accent", "font-bold");
    expect(screen.getByRole("heading", { name: "MEAT" })).toHaveClass("text-heading-accent");
    expect(screen.getByRole("heading", { name: "Specificity gaps" })).toHaveClass("text-heading-accent");
    expect(screen.getByText("Met", { selector: "p" })).toBeInTheDocument();
    expect(screen.getByText("Follow-up of diabetes and blood pressure")).toBeInTheDocument();
    expect(screen.getByText("92")).toBeInTheDocument();
    expect(screen.getByText("of 100")).toBeInTheDocument();
    const meat = screen.getByRole("list", { name: "Monitor, evaluate, assess and treat for each condition" });
    const rows = within(meat).getAllByRole("listitem");
    expect(rows[0]).toHaveTextContent("Type 2 diabetes E11.65 Met");
    expect(rows[1]).toHaveTextContent("Hyperlipidemia E78.5 Not met");
    const gap = screen.getByRole("button", { name: /CKD stage not documented/ });
    expect(gap).toHaveTextContent("High");
    expect(gap).toHaveTextContent("The stage decides the code.");
    expect(screen.queryByText("Document the CKD stage.")).not.toBeInTheDocument();
    await user.click(gap);
    expect(screen.getByText("Document the CKD stage.")).toBeInTheDocument();
    expect(screen.getByText("“CKD, stable”")).toBeInTheDocument();
  });

  it("opens each condition to why MEAT is met or not, its sentence and one line per element", async () => {
    const elements = { monitor: { state: "no", quote: "" }, evaluate: { state: "met", quote: "A1c 8.4" }, assess: { state: "met", quote: "Type 2 diabetes" }, treat: { state: "met", quote: "increase metformin" } };
    const rated = finding({ ...DIABETES, detail: { ...DIABETES.detail, meat_elements: elements } });
    const user = renderCdi(noteDetail([rated, LIPIDS], analysis([NECESSITY_MET])));
    const diabetes = screen.getByRole("button", { name: /^Type 2 diabetes E11\.65 Monitor: not met, .*Treat: met, Met$/ });
    expect(screen.getAllByRole("button", { name: /Treat: not rated/ })).toHaveLength(1);
    expect(screen.queryByText("“increase metformin”")).not.toBeInTheDocument();
    await user.click(diabetes);
    expect(diabetes).toHaveAttribute("aria-expanded", "true");
    expect(screen.getByText("“increase metformin”")).toBeVisible();
    expect(screen.getByText("Not documented")).toBeInTheDocument();
    expect(screen.getByText("A1c reviewed, metformin increased.")).toBeInTheDocument();
  });

  it("shows Guidance and Claim checks open under their headings, and every other row open with its summary", () => {
    const read = analysis([NECESSITY_MET], [LINK], 92) as { analysis: { cdi: Record<string, unknown> } };
    read.analysis.cdi.summaryGuidance = "Document the CKD stage when it is known.";
    renderCdi(noteDetail([DIABETES, LIPIDS], read as never));
    expect(screen.getByRole("heading", { name: "Guidance" })).toHaveClass("text-heading-accent");
    expect(screen.getByText("Document the CKD stage when it is known.")).toBeVisible();
    const claims = screen.getByRole("region", { name: "Claim checks" });
    expect(within(claims).getByRole("heading", { level: 2, name: "Claim checks" })).toHaveClass("text-heading-accent");
    expect(within(claims).getByRole("button", { name: /^Same-day claims/ })).toHaveAttribute("aria-expanded", "true");
    expect(within(claims).getByRole("button", { name: /^Billed codes/ })).toHaveAttribute("aria-expanded", "true");
    expect(within(claims).getByRole("heading", { level: 3, name: /^Billed codes/ })).toBeInTheDocument();
    expect(within(claims).queryByRole("heading", { level: 4 })).not.toBeInTheDocument();
    const links = screen.getByRole("button", { name: /^Code linking/ });
    expect(links).toHaveTextContent("1 opportunity");
    expect(links).toHaveAttribute("aria-expanded", "true");
    expect(screen.getByText(LINK.suggestion)).toBeInTheDocument();
  });

  it("leaves the education notes and the suggested assessment and plan to To fix", () => {
    const read = analysis([NECESSITY_MET]) as { analysis: { cdi: Record<string, unknown> } };
    read.analysis.cdi.refinedAssessmentPlan = "1. Diabetes: [plan].";
    renderCdi(noteDetail([DIABETES, LIPIDS], read as never));
    expect(screen.queryByRole("button", { name: /^Notes for provider education/ })).not.toBeInTheDocument();
    expect(screen.queryByRole("group", { name: "Suggested assessment and plan" })).not.toBeInTheDocument();
  });

  it("lists the diagnoses documented and not billed with their Add or Skip, and how many wait for a decision", () => {
    const added = finding({ key: "dx:N18.30", action: "add", code_before: null, code_after: "N18.30", choice: "add", allowed: ["add", "skip"], title: "Chronic kidney disease, stage 3" });
    const removal = finding({ key: "dx:E11.9", action: "remove", code_before: "E11.9", choice: "accept", allowed: ["accept", "keep"], title: "Type 2 diabetes without complications" });
    renderCdi(noteDetail([DIABETES, added, removal], analysis([NECESSITY_MET])));
    const section = screen.getByRole("region", { name: "Documented, not billed" });
    expect(within(section).getByRole("heading", { level: 2, name: "Documented, not billed" })).toHaveClass("text-heading-accent");
    expect(section).toHaveTextContent("1 to decide");
    expect(within(section).getByText("Chronic kidney disease, stage 3")).toBeInTheDocument();
    expect(within(section).queryByText("Type 2 diabetes without complications")).not.toBeInTheDocument();
    expect(within(section).getByText("Add", { exact: true })).toBeInTheDocument();
  });

  it("hides a section that has nothing and says Not met without a tick", () => {
    renderCdi(noteDetail([], analysis([{ ...NECESSITY_MET, compliant: false }])));
    expect(screen.getByText("Not met", { selector: "p" })).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "MEAT" })).not.toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Specificity gaps" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /^Code linking/ })).not.toBeInTheDocument();
    expect(screen.queryByRole("region", { name: "Documented, not billed" })).not.toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Guidance" })).not.toBeInTheDocument();
  });
});
