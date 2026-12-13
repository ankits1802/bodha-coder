import type { TabItem } from "@/components/ui/Tabs";
import type { NoteDetail } from "@/lib/api/types";
import { auditScore, hasAuditChecks } from "./auditView";
import { cdiScore, meatRows, specificityGaps } from "./cdiView";
import { COMPLIANCE_SEVERITY } from "./findings";
import { fixRowKey, noteFixes } from "./fixChoices";
import { needsDecision, type ReviewCategory, type ReviewGroups, type ReviewRow } from "./reviewList";
import { REVIEW_TABS, type ReviewTab } from "./reviewView";
import { REVIEW_TEXT } from "./strings";

export interface ShownEntry {
  row: string;
  section: string | null;
}

export const SECTIONS = {
  visit: "visit",
  changes: "changes",
  plan: "plan",
  claims: "claims",
  guidance: "guidance",
  hcc: "hcc",
  mips: "mips",
  day: "day",
  supported: "supported",
  billed: "billed",
  evidence: "evidence",
  education: "education",
  links: "links",
} as const;

export interface Blocker {
  key: string;
  title: string;
  category: ReviewCategory;
  tab: ReviewTab;
  section: string | null;
}

type TabSource = Pick<NoteDetail, "analysis" | "findings" | "requests" | "same_visits" | "fixes">;

const BLOCKER_TABS: Record<ReviewCategory, ReviewTab> = { changes: "overview", hcc: "cdi", audit: "audit", questions: "fix" };
const BLOCKER_ORDER: readonly ReviewCategory[] = ["changes", "hcc", "audit", "questions"];

export function evidenceRowKey(key: string): string {
  return `evidence:${key}`;
}

export function tabRows(groups: ReviewGroups, tab: ReviewTab): ReviewRow[] {
  if (tab === "overview") return groups.changes;
  if (tab === "cdi") return groups.hcc;
  if (tab === "fix") return groups.questions;
  if (tab === "audit") return groups.audit;
  return [];
}

export function sectionOf(row: ReviewRow): string | null {
  if (row.category === "changes") return SECTIONS.changes;
  if (row.category === "hcc") return SECTIONS.hcc;
  return row.category === "audit" ? row.finding.key : null;
}

export function decisionSections(groups: ReviewGroups): Set<string> {
  const rows = [...groups.changes, ...groups.hcc, ...groups.audit].filter(needsDecision);
  return new Set(rows.map(sectionOf).filter((section): section is string => section !== null));
}

export function tabEntries(detail: TabSource, groups: ReviewGroups, tab: ReviewTab): Map<string, ShownEntry> {
  const entries = new Map<string, ShownEntry>();
  for (const row of tabRows(groups, tab)) {
    const section = sectionOf(row);
    entries.set(row.finding.key, { row: row.finding.key, section });
    for (const gap of row.wording) entries.set(gap.key, { row: row.finding.key, section });
  }
  if (tab === "overview") {
    const em = detail.findings.find((finding) => finding.kind === "em");
    if (em && !entries.has(em.key)) entries.set(em.key, { row: evidenceRowKey(em.key), section: SECTIONS.evidence });
  }
  if (tab === "cdi") {
    for (const finding of groups.supported) entries.set(finding.key, { row: finding.key, section: SECTIONS.supported });
    for (const gap of specificityGaps(detail.findings)) entries.set(gap.key, { row: gap.key, section: gap.key });
    for (const row of meatRows(detail.findings)) entries.set(row.finding.key, { row: row.finding.key, section: null });
  }
  if (tab === "fix") {
    for (const item of noteFixes(detail)) {
      if (item.finding_key && !entries.has(item.finding_key)) entries.set(item.finding_key, { row: fixRowKey(item), section: null });
    }
  }
  return entries;
}

export function fixCount(detail: Pick<NoteDetail, "fixes">, groups: ReviewGroups): number {
  return groups.questions.length + noteFixes(detail).length;
}

export function tabCounts(detail: TabSource, groups: ReviewGroups): Record<ReviewTab, number | null> {
  return { overview: null, cdi: cdiScore(detail), audit: auditScore(detail), fix: fixCount(detail, groups) || null };
}

function hasContent(detail: TabSource, groups: ReviewGroups, tab: ReviewTab): boolean {
  if (tab === "audit") return groups.audit.length > 0 || hasAuditChecks(detail.analysis?.audit);
  if (tab === "fix") return fixCount(detail, groups) > 0 || detail.requests.length > 0;
  return true;
}

export function shownTabs(detail: TabSource, groups: ReviewGroups, current: ReviewTab): ReviewTab[] {
  return REVIEW_TABS.filter((tab) => tab === current || hasContent(detail, groups, tab));
}

export function blockers(groups: ReviewGroups): Blocker[] {
  return BLOCKER_ORDER.flatMap((category) =>
    groups[category]
      .filter((row) => row.blocking)
      .map((row) => ({ key: row.finding.key, title: row.finding.title, category, tab: BLOCKER_TABS[category], section: sectionOf(row) })),
  );
}

export function blockerCounts(items: Blocker[]): Record<ReviewTab, number> {
  const counts: Record<ReviewTab, number> = { overview: 0, cdi: 0, audit: 0, fix: 0 };
  for (const item of items) counts[item.tab] += 1;
  return counts;
}

function holdsCriticalRisk(groups: ReviewGroups): boolean {
  return groups.audit.some((row) => row.blocking && row.finding.kind === "audit_risk" && row.finding.severity === COMPLIANCE_SEVERITY);
}

export function tabItems(detail: TabSource, groups: ReviewGroups, current: ReviewTab): TabItem<ReviewTab>[] {
  const counts = tabCounts(detail, groups);
  const blocked = blockerCounts(blockers(groups));
  blocked.overview += detail.same_visits.length;
  const critical = holdsCriticalRisk(groups);
  return shownTabs(detail, groups, current).map((value) => ({
    value,
    label: REVIEW_TEXT.tabs[value],
    short: REVIEW_TEXT.shortTabs[value],
    count: counts[value],
    attention: blocked[value] > 0 ? REVIEW_TEXT.blockers.tab(blocked[value]) : null,
    attentionTone: value === "audit" && critical ? "bad" : "warn",
  }));
}
