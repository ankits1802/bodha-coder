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
    expect(screen.getByRole("heading", { name: "Medical necessity" })).toBeInTheDocument();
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

  it("folds what moved from the overview into rows with a summary, nothing dropped", async () => {
    const user = renderCdi(noteDetail([DIABETES, LIPIDS], analysis([NECESSITY_MET], [LINK], 92)));
    const education = screen.getByRole("button", { name: /^Notes for provider education/ });
    expect(education).toHaveTextContent("2 conditions");
    await user.click(education);
    expect(screen.getByText("History only.")).toBeInTheDocument();
    const links = screen.getByRole("button", { name: /^Code linking/ });
    expect(links).toHaveTextContent("1 opportunity");
    await user.click(links);
    expect(screen.getByText(LINK.suggestion)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /^Billed codes/ })).toHaveAttribute("aria-expanded", "false");
  });

  it("hides a section that has nothing and says Not met without a tick", () => {
    renderCdi(noteDetail([], analysis([{ ...NECESSITY_MET, compliant: false }])));
    expect(screen.getByText("Not met", { selector: "p" })).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "MEAT" })).not.toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Specificity gaps" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /^Code linking/ })).not.toBeInTheDocument();
  });
});
