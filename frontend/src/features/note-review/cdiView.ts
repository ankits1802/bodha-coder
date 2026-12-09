import type { CodeLinkingOpportunity, Finding, NoteDetail } from "@/lib/api/types";
import { SEVERITY_ORDER, isRiskFinding, textValue } from "./findings";

export interface Necessity {
  met: boolean;
  note: string | null;
}

export type MeatState = "met" | "not_met" | "uncertain" | "unknown";

export interface MeatRow {
  finding: Finding;
  code: string | null;
  state: MeatState;
  meat: string | null;
}

type CdiSource = Pick<NoteDetail, "analysis" | "findings">;

const NECESSITY = "medical necessity";
const MEAT_STATES: Record<string, MeatState> = {
  supported: "met",
  needs_specificity: "met",
  unsupported: "not_met",
  suspected: "uncertain",
};

function mentionsNecessity(text: string): boolean {
  return text.toLowerCase().includes(NECESSITY);
}

export function medicalNecessity(detail: CdiSource): Necessity | null {
  const standard = detail.analysis?.audit.cmsCDICompliance?.find((item) => mentionsNecessity(item.standard)) ?? null;
  const risk = detail.findings.find((item) => item.kind === "audit_risk" && mentionsNecessity(item.title));
  if (risk) return { met: false, note: textValue(standard?.note) ?? textValue(risk.reasoning) };
  return standard ? { met: standard.compliant, note: textValue(standard.note) } : null;
}

export function meatRows(findings: Finding[]): MeatRow[] {
  return findings
    .filter((item) => item.kind === "diagnosis" && !isRiskFinding(item) && (textValue(item.detail.meat) || textValue(item.detail.status)))
    .map((item) => ({
      finding: item,
      code: item.code_after ?? item.code_before,
      state: MEAT_STATES[textValue(item.detail.status) ?? ""] ?? "unknown",
      meat: textValue(item.detail.meat),
    }));
}

function priorityRank(finding: Finding): number {
  const at = SEVERITY_ORDER.indexOf(finding.severity ?? "");
  return at < 0 ? SEVERITY_ORDER.length : at;
}

export function specificityGaps(findings: Finding[]): Finding[] {
  return findings.filter((item) => item.kind === "cdi_gap").sort((a, b) => priorityRank(a) - priorityRank(b));
}

export function codeLinks(detail: Pick<NoteDetail, "analysis">): CodeLinkingOpportunity[] {
  return detail.analysis?.cdi.codeLinkingOpportunities ?? [];
}

export function cdiScore(detail: Pick<NoteDetail, "analysis">): number | null {
  const score = detail.analysis?.cdi.overallCDIScore;
  return typeof score === "number" ? score : null;
}

export function cdiCount(detail: CdiSource): number {
  return specificityGaps(detail.findings).length + codeLinks(detail).length;
}

export function hasCdi(detail: CdiSource): boolean {
  return medicalNecessity(detail) !== null || meatRows(detail.findings).length > 0 || cdiCount(detail) > 0;
}
