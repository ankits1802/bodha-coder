import type { StatusTone } from "@/components/ui/StatusDot";
import type { CodeLinkingOpportunity, Finding, NoteDetail } from "@/lib/api/types";
import { SEVERITY_ORDER, isRiskFinding, recordValue, textValue } from "./findings";

export interface Necessity {
  met: boolean;
  note: string | null;
}

export type MeatState = "met" | "not_met" | "uncertain" | "unknown";
export type MeatElementName = "monitor" | "evaluate" | "assess" | "treat";
export type MeatElementState = "met" | "not_found" | "no" | "unrated";

export interface MeatElement {
  name: MeatElementName;
  state: MeatElementState;
  quote: string | null;
}

export interface MeatRow {
  finding: Finding;
  code: string | null;
  state: MeatState;
  meat: string | null;
  elements: MeatElement[] | null;
}

type CdiSource = Pick<NoteDetail, "analysis" | "findings">;

const NECESSITY = "medical necessity";
const MEAT_ELEMENTS: readonly MeatElementName[] = ["monitor", "evaluate", "assess", "treat"];
const ELEMENT_STATES: readonly MeatElementState[] = ["met", "not_found", "no"];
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

function meatElement(name: MeatElementName, stored: Record<string, unknown> | null): MeatElement {
  const element = recordValue(stored?.[name]);
  const state = ELEMENT_STATES.find((known) => known === element?.state) ?? "unrated";
  return { name, state, quote: state === "met" || state === "not_found" ? textValue(element?.quote) : null };
}

function meatElements(finding: Finding): MeatElement[] | null {
  const stored = recordValue(finding.detail.meat_elements);
  return stored ? MEAT_ELEMENTS.map((name) => meatElement(name, stored)) : null;
}

export function meatRows(findings: Finding[]): MeatRow[] {
  const rows = findings
    .filter((item) => item.kind === "diagnosis" && !isRiskFinding(item) && (textValue(item.detail.meat) || textValue(item.detail.status)))
    .map((item) => ({
      finding: item,
      code: item.code_after ?? item.code_before,
      state: MEAT_STATES[textValue(item.detail.status) ?? ""] ?? "unknown",
      meat: textValue(item.detail.meat),
      elements: meatElements(item),
    }));
  if (rows.every((row) => row.elements === null)) return rows;
  return rows.map((row) => ({ ...row, elements: row.elements ?? MEAT_ELEMENTS.map((name) => meatElement(name, null)) }));
}

export function hasRatedElements(elements: MeatElement[] | null): elements is MeatElement[] {
  return elements !== null && elements.some((element) => element.state !== "unrated");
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

const PRIORITY_TONES: Record<string, StatusTone> = { Critical: "bad", High: "bad", Medium: "warn", Low: "low" };

export function priorityTone(priority: string | null): StatusTone {
  return (priority && PRIORITY_TONES[priority]) || "neutral";
}

export function meatMissed(rows: MeatRow[]): number {
  return rows.filter((row) => row.state === "not_met").length;
}
