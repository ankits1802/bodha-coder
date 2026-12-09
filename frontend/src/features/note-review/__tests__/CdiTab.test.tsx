import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { CdiTab } from "../components/CdiTab";
import { medicalNecessity, meatRows } from "../cdiView";
import { finding, noteDetail } from "./fixtures";

const NECESSITY_MET = { standard: "Medical necessity", compliant: true, note: "Follow-up of diabetes and blood pressure" };
const DIABETES = finding({ key: "dx:E11.65", code_before: "E11.65", title: "Type 2 diabetes", detail: { meat: "A1c reviewed, metformin increased.", status: "supported" } });
const LIPIDS = finding({ key: "dx:E78.5", action: "remove", code_before: "E78.5", title: "Hyperlipidemia", detail: { meat: "History only.", status: "unsupported" } });
const SUSPECT = finding({ key: "dx:R05.9", action: "ask", code_before: null, code_after: "R05.9", title: "Cough", detail: { meat: "Probable pneumonia.", status: "suspected" } });
const REPLACED = finding({ key: "dx:E11.9", action: "replace", code_before: "E11.9", code_after: "E11.65", title: "Diabetes", detail: { meat: "Assessed with A1c." } });
const GAP = finding({
  kind: "cdi_gap",
  key: "cdigap-1",
  action: "info",
  code_before: "N18.30",
  code_after: null,
  severity: "High",
  title: "CKD stage not documented",
  reasoning: "The stage decides the code.",
  evidence: ["CKD, stable"],
  detail: { recommendation: "Document the CKD stage." },
});
const LINK = { diagnosis: "E11.65 with N18.30", relatedFindings: "Diabetes and CKD both assessed", suggestion: "Link the CKD to diabetes if the provider confirms the cause." };

function analysis(cms: unknown[], links: unknown[] = [], score: number | null = null) {
  return { analysis: { status: "succeeded", cdi: { codeLinkingOpportunities: links, overallCDIScore: score }, audit: { cmsCDICompliance: cms } } as never };
}

describe("medical necessity", () => {
  it("reads met or not met from the audit's medical-necessity standard", () => {
    expect(medicalNecessity(noteDetail([], analysis([NECESSITY_MET])))).toEqual({ met: true, note: "Follow-up of diabetes and blood pressure" });
    expect(medicalNecessity(noteDetail([], analysis([{ ...NECESSITY_MET, compliant: false, note: "" }])))).toEqual({ met: false, note: null });
    expect(medicalNecessity(noteDetail([], analysis([{ standard: "Legibility", compliant: true, note: "" }])))).toBeNull();
  });

  it("is not met while the read names a No medical necessity risk", () => {
    const risk = finding({ kind: "audit_risk", key: "risk-1", action: "info", code_before: null, title: "No medical necessity", reasoning: "Document medical necessity clearly" });
    expect(medicalNecessity(noteDetail([risk], analysis([NECESSITY_MET])))).toEqual({ met: false, note: "Follow-up of diabetes and blood pressure" });
    expect(medicalNecessity(noteDetail([risk]))).toEqual({ met: false, note: "Document medical necessity clearly" });
  });
});

describe("MEAT for each condition", () => {
  it("shows what each diagnosis finding stores, and no rating where none is stored", () => {
    expect(meatRows([DIABETES, LIPIDS, SUSPECT, REPLACED]).map((row) => [row.code, row.state])).toEqual([
      ["E11.65", "met"],
      ["E78.5", "not_met"],
      ["R05.9", "uncertain"],
      ["E11.65", "unknown"],
    ]);
    expect(meatRows([finding({ key: "hcc:18", detail: { meat: "x", status: "supported" } }), finding({})])).toEqual([]);
  });
});

describe("the CDI tab", () => {
  it("leads with medical necessity, then MEAT per condition, the specificity gaps and the code links", async () => {
    const user = userEvent.setup();
    render(<CdiTab detail={noteDetail([DIABETES, LIPIDS, GAP], analysis([NECESSITY_MET], [LINK], 92))} />);
    expect(screen.getByText("Met")).toBeInTheDocument();
    expect(screen.getByText("Follow-up of diabetes and blood pressure")).toBeInTheDocument();
    expect(screen.getByText("92")).toBeInTheDocument();
    const meat = screen.getByRole("list", { name: "Monitor, evaluate, assess and treat for each condition" });
    const rows = within(meat).getAllByRole("listitem");
    expect(rows[0]).toHaveTextContent("Type 2 diabetesE11.65MEAT met");
    expect(rows[1]).toHaveTextContent("HyperlipidemiaE78.5MEAT not met");
    const gap = screen.getByRole("button", { name: /CKD stage not documented/ });
    expect(gap).toHaveTextContent("High priority");
    expect(screen.queryByText("Document the CKD stage.")).not.toBeInTheDocument();
    await user.click(gap);
    expect(screen.getByText("Document the CKD stage.")).toBeInTheDocument();
    expect(screen.getByText("“CKD, stable”")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /E11.65 with N18.30/ }));
    expect(screen.getByText(LINK.suggestion)).toBeInTheDocument();
  });

  it("hides a section that has nothing and says Not met without a tick", () => {
    render(<CdiTab detail={noteDetail([], analysis([{ ...NECESSITY_MET, compliant: false }]))} />);
    expect(screen.getByText("Not met")).toBeInTheDocument();
    expect(screen.queryByText("MEAT")).not.toBeInTheDocument();
    expect(screen.queryByText("Specificity gaps")).not.toBeInTheDocument();
    expect(screen.queryByText("Code linking")).not.toBeInTheDocument();
  });
});
