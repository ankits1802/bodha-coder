import type { NoteDetail } from "@/lib/api/types";
import { auditScore, hasAuditChecks } from "./auditView";
import { cdiCount, hasCdi, meatRows, specificityGaps } from "./cdiView";
import { needsDecision, type ReviewGroups, type ReviewRow } from "./reviewList";
import { REVIEW_TABS, type ReviewTab } from "./reviewView";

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
} as const;

type TabSource = Pick<NoteDetail, "analysis" | "findings" | "requests">;

export function tabRows(groups: ReviewGroups, tab: ReviewTab): ReviewRow[] {
  if (tab === "overview") return [...groups.changes, ...groups.hcc];
  if (tab === "questions") return groups.questions;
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
    for (const finding of groups.supported) entries.set(finding.key, { row: finding.key, section: SECTIONS.supported });
  }
  if (tab === "cdi") {
    for (const gap of specificityGaps(detail.findings)) entries.set(gap.key, { row: gap.key, section: gap.key });
    for (const row of meatRows(detail.findings)) entries.set(row.finding.key, { row: row.finding.key, section: null });
  }
  return entries;
}

export function tabCounts(detail: TabSource, groups: ReviewGroups): Record<ReviewTab, number | null> {
  return { overview: null, cdi: cdiCount(detail) || null, audit: auditScore(detail), questions: groups.questions.length || null };
}

function hasContent(detail: TabSource, groups: ReviewGroups, tab: ReviewTab): boolean {
  if (tab === "cdi") return hasCdi(detail);
  if (tab === "audit") return groups.audit.length > 0 || hasAuditChecks(detail.analysis?.audit);
  if (tab === "questions") return groups.questions.length > 0 || detail.requests.length > 0;
  return true;
}

export function shownTabs(detail: TabSource, groups: ReviewGroups, current: ReviewTab): ReviewTab[] {
  return REVIEW_TABS.filter((tab) => tab === current || hasContent(detail, groups, tab));
}
