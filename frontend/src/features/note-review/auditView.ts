import type { AnalysisView, CodingComplianceCheck, NoteDetail, NoteDocumentation } from "@/lib/api/types";
import { textValue } from "./findings";
import { REVIEW_TEXT } from "./strings";

export type CheckState = "pass" | "fail" | "warn";

export interface CheckLine {
  key: string;
  label: string;
  state: CheckState;
  note: string | null;
  flag?: string | null;
}

type Audit = AnalysisView["audit"];

const CODING_STATES: Record<CodingComplianceCheck["status"], CheckState> = { Pass: "pass", Fail: "fail", Warning: "warn" };
const ROS_ELEMENT = "review of systems";
const EXAM_ELEMENT = "physical exam";
const WORDS = REVIEW_TEXT.readiness;
export const SCORE_MAX = 100;

function names(label: string, element: string): boolean {
  return label.trim().toLowerCase().startsWith(element);
}

export function documentationFlag(label: string, documentation: NoteDocumentation | null): string | null {
  if (documentation === null) return null;
  const { ros, exam } = documentation;
  if (names(label, ROS_ELEMENT)) return ros?.minimal ? WORDS.rosMinimal(ros.count) : null;
  if (!names(label, EXAM_ELEMENT) || !exam) return null;
  const notes = [...(exam.minimal ? [WORDS.examSystems(exam.count)] : []), ...exam.vitals_only.map(WORDS.vitalsOnly)];
  return notes.length > 0 ? notes.join(" · ") : null;
}

export function flaggedLines(lines: CheckLine[], documentation: NoteDocumentation | null): CheckLine[] {
  return lines.map((line) => ({ ...line, flag: documentationFlag(line.label, documentation) }));
}

export function requiredLines(audit: Audit | null | undefined): CheckLine[] {
  return (audit?.requiredElements ?? []).map((item) => ({
    key: item.element,
    label: item.element,
    state: item.present ? "pass" : "fail",
    note: textValue(item.deficiency),
  }));
}

export function codingLines(audit: Audit | null | undefined): CheckLine[] {
  return (audit?.codingCompliance ?? []).map((item) => ({
    key: item.check,
    label: item.check,
    state: CODING_STATES[item.status],
    note: textValue(item.finding),
  }));
}

export function standardLines(audit: Audit | null | undefined): CheckLine[] {
  return (audit?.cmsCDICompliance ?? []).map((item) => ({
    key: item.standard,
    label: item.standard,
    state: item.compliant ? "pass" : "fail",
    note: textValue(item.note),
  }));
}

export function passing(lines: CheckLine[]): number {
  return lines.filter((line) => line.state === "pass").length;
}

export function auditScore(detail: Pick<NoteDetail, "analysis">): number | null {
  const score = detail.analysis?.audit.overallComplianceScore;
  if (typeof score !== "number" || !Number.isFinite(score)) return null;
  return Math.min(SCORE_MAX, Math.max(0, Math.round(score)));
}

export function hasAuditChecks(audit: Audit | null | undefined): boolean {
  if (!audit) return false;
  return Boolean(audit.auditSummary) || [requiredLines(audit), codingLines(audit), standardLines(audit)].some((lines) => lines.length > 0);
}
