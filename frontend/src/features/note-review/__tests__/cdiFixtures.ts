import { finding } from "./fixtures";

export const NECESSITY_MET = { standard: "Medical necessity", compliant: true, note: "Follow-up of diabetes and blood pressure" };
export const DIABETES = finding({ key: "dx:E11.65", code_before: "E11.65", title: "Type 2 diabetes", detail: { meat: "A1c reviewed, metformin increased.", status: "supported" } });
export const LIPIDS = finding({ key: "dx:E78.5", action: "remove", code_before: "E78.5", title: "Hyperlipidemia", detail: { meat: "History only.", status: "unsupported" } });
export const SUSPECT = finding({ key: "dx:R05.9", action: "ask", code_before: null, code_after: "R05.9", title: "Cough", detail: { meat: "Probable pneumonia.", status: "suspected" } });
export const REPLACED = finding({ key: "dx:E11.9", action: "replace", code_before: "E11.9", code_after: "E11.65", title: "Diabetes", detail: { meat: "Assessed with A1c." } });
export const GAP = finding({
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
export const LINK = { diagnosis: "E11.65 with N18.30", relatedFindings: "Diabetes and CKD both assessed", suggestion: "Link the CKD to diabetes if the provider confirms the cause." };

export function analysis(cms: unknown[], links: unknown[] = [], score: number | null = null) {
  return { analysis: { status: "succeeded", cdi: { codeLinkingOpportunities: links, overallCDIScore: score }, audit: { cmsCDICompliance: cms } } as never };
}
