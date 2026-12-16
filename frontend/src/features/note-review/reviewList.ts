import type { Finding, NoteDetail } from "@/lib/api/types";
import { isDecidable } from "./decisionFlow";
import { CODE_KINDS, COMPLIANCE_SEVERITY, SEVERITY_ORDER, isCodeFinding, isQuestion } from "./findings";

export type ReviewCategory = "questions" | "changes" | "documented" | "audit" | "hcc";

export interface ReviewRow {
  finding: Finding;
  category: ReviewCategory;
  blocking: boolean;
  undecided: boolean;
  wording: Finding[];
}

export type ReviewGroups = Record<ReviewCategory, ReviewRow[]> & { supported: Finding[] };

const SUSPECTED_PREFIX = "hcc:";
const VISIT_KIND = "em";
const DECIDING_STATUS = "ready";
const KEEP_WITH_REASON = "keep_with_reason";
const AUDIT_KINDS: readonly string[] = ["audit_risk", "audit_finding"];
const CODE_CATEGORIES: readonly ReviewCategory[] = ["changes", "documented"];
const CATEGORIES: readonly ReviewCategory[] = ["questions", "changes", "documented", "audit", "hcc"];

function categoryOf(finding: Finding): ReviewCategory | null {
  if (finding.key.startsWith(SUSPECTED_PREFIX)) return "hcc";
  if (AUDIT_KINDS.includes(finding.kind)) return "audit";
  if (isQuestion(finding)) return "questions";
  if (!isCodeFinding(finding)) return null;
  return isDocumentedAddition(finding) ? "documented" : "changes";
}

function isDocumentedAddition(finding: Finding): boolean {
  return finding.kind !== VISIT_KIND && finding.action === "add" && finding.code_before === null;
}

export function isFixedInBilledCodes(finding: Finding): boolean {
  return finding.kind !== VISIT_KIND && finding.action === "review" && finding.code_before !== null;
}

export function keepsWithReason(finding: Finding): boolean {
  if (finding.action !== "review" || finding.code_before === null) return false;
  return finding.kind === VISIT_KIND || finding.detail[KEEP_WITH_REASON] === true;
}

function isKeptWithReason(finding: Finding): boolean {
  return keepsWithReason(finding) && finding.choice === "keep" && finding.override !== null;
}

export function isBlocking(finding: Finding, detail: Pick<NoteDetail, "note">): boolean {
  if (finding.override_needed || finding.decide_again) return true;
  if (finding.action === "review" && finding.code_before !== null) return !isKeptWithReason(finding);
  return finding.kind === "audit_risk" && finding.severity === COMPLIANCE_SEVERITY && detail.note.lane === "compliance";
}

export function isSupported(finding: Finding): boolean {
  return isCodeFinding(finding) && finding.action === "keep" && !finding.override_needed && !finding.decide_again;
}

function isUndecided(finding: Finding, category: ReviewCategory, detail: Pick<NoteDetail, "note">): boolean {
  return detail.note.status === DECIDING_STATUS && CODE_CATEGORIES.includes(category) && isDecidable(finding) && !finding.decided;
}

export function needsDecision(row: ReviewRow): boolean {
  return row.blocking || row.undecided;
}

function wordingFor(finding: Finding, gaps: Finding[]): Finding[] {
  if (!isCodeFinding(finding)) return [];
  const codes = [finding.code_before, finding.code_after].filter((code): code is string => code !== null);
  return gaps.filter((gap) => codes.some((code) => code === gap.code_before || code === gap.code_after));
}

function dollars(finding: Finding): number {
  return finding.amount_change === null ? -1 : Math.abs(finding.amount_change);
}

function kindRank(finding: Finding): number {
  const at = CODE_KINDS.indexOf(finding.kind);
  return at < 0 ? CODE_KINDS.length : at;
}

function severityRank(finding: Finding): number {
  const at = SEVERITY_ORDER.indexOf(finding.severity ?? "");
  return at < 0 ? SEVERITY_ORDER.length : at;
}

export function byImpact(a: ReviewRow, b: ReviewRow): number {
  return dollars(b.finding) - dollars(a.finding) || kindRank(a.finding) - kindRank(b.finding);
}

function auditRank(finding: Finding): number {
  return finding.kind === "audit_risk" ? 0 : 1;
}

function byOrder(a: ReviewRow, b: ReviewRow): number {
  if (a.blocking !== b.blocking) return a.blocking ? -1 : 1;
  if (a.category === "audit") return severityRank(a.finding) - severityRank(b.finding) || auditRank(a.finding) - auditRank(b.finding);
  return CODE_CATEGORIES.includes(a.category) ? byImpact(a, b) : 0;
}

export function reviewGroups(detail: Pick<NoteDetail, "note" | "findings">): ReviewGroups {
  const gaps = detail.findings.filter((finding) => finding.kind === "cdi_gap");
  const groups: ReviewGroups = { questions: [], changes: [], documented: [], audit: [], hcc: [], supported: [] };
  for (const finding of detail.findings) {
    const category = categoryOf(finding);
    if (category === null) continue;
    if (isSupported(finding)) {
      groups.supported.push(finding);
      continue;
    }
    const undecided = isUndecided(finding, category, detail);
    groups[category].push({ finding, category, blocking: isBlocking(finding, detail), undecided, wording: wordingFor(finding, gaps) });
  }
  for (const category of CATEGORIES) groups[category].sort(byOrder);
  return groups;
}

export function supportedToAccept(groups: ReviewGroups): Finding[] {
  return groups.supported.filter((finding) => {
    const accepting = finding.allowed[0];
    return !finding.decided && accepting !== undefined && !finding.departing_choices.includes(accepting);
  });
}
