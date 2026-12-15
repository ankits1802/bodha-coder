import type { TabItem } from "@/components/ui/Tabs";
import type { NoteDetail } from "@/lib/api/types";
import { auditScore, hasAuditChecks } from "./auditView";
import { cdiScore, meatRows, specificityGaps } from "./cdiView";
import { COMPLIANCE_SEVERITY } from "./findings";
import { fixRowKey, noteFixes } from "./fixChoices";
import { fixSectionId, hasProviderNotes, providerNotes } from "./fixSections";
import { isFixedInBilledCodes, needsDecision, type ReviewCategory, type ReviewGroups, type ReviewRow } from "./reviewList";
import { REVIEW_TABS, type ReviewTab } from "./reviewView";
import { REVIEW_TEXT } from "./strings";

export interface ShownEntry {
  row: string;
  section: string | null;
}

export const SECTIONS = {
  claims: "claims",
  hcc: "hcc",
  mips: "mips",
  day: "day",
  supported: "supported",
  billed: "billed",
  evidence: "evidence",
  links: "links",
} as const;

export type BlockerPlace = ReviewCategory | "billed";

export interface Blocker {
  key: string;
  row: string;
  title: string;
  place: BlockerPlace;
  tab: ReviewTab;
  section: string | null;
}

type TabSource = Pick<NoteDetail, "analysis" | "findings" | "requests" | "same_visits" | "fixes">;

export const BILLED_TAB: ReviewTab = "cdi";
export const BILLED_ROW = "billed-codes";
const BLOCKER_TABS: Record<BlockerPlace, ReviewTab> = { changes: "overview", audit: "overview", documented: "cdi", billed: BILLED_TAB, hcc: "cdi", questions: "fix" };
const BLOCKER_ORDER: readonly ReviewCategory[] = ["changes", "audit", "documented", "hcc", "questions"];
const PLACE_ORDER: readonly BlockerPlace[] = ["changes", "audit", "documented", "billed", "hcc", "questions"];

export function evidenceRowKey(key: string): string {
  return `evidence:${key}`;
}

export function tabRows(groups: ReviewGroups, tab: ReviewTab): ReviewRow[] {
  if (tab === "overview") return [...groups.changes, ...groups.audit];
  if (tab === "cdi") return [...groups.documented, ...groups.hcc];
  if (tab === "audit") return groups.audit;
  return groups.questions;
}

export function sectionOf(row: ReviewRow): string | null {
  if (row.category === "hcc") return SECTIONS.hcc;
  if (row.category === "audit") return row.finding.key;
  return row.category === "questions" ? fixSectionId("questions") : null;
}

export function decisionSections(groups: ReviewGroups): Set<string> {
  const rows = BLOCKER_ORDER.flatMap((category) => groups[category]).filter(needsDecision);
  return new Set(rows.map(sectionOf).filter((section): section is string => section !== null));
}

function rowEntries(rows: ReviewRow[]): Map<string, ShownEntry> {
  const entries = new Map<string, ShownEntry>();
  for (const row of rows) {
    const section = sectionOf(row);
    entries.set(row.finding.key, { row: row.finding.key, section });
    for (const gap of row.wording) entries.set(gap.key, { row: row.finding.key, section });
  }
  return entries;
}

export function tabEntries(detail: TabSource, groups: ReviewGroups, tab: ReviewTab): Map<string, ShownEntry> {
  const entries = rowEntries(tabRows(groups, tab));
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
      if (item.finding_key && !entries.has(item.finding_key)) entries.set(item.finding_key, { row: fixRowKey(item), section: fixSectionId(item.group) });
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
  if (tab !== "fix") return true;
  return fixCount(detail, groups) > 0 || detail.requests.length > 0 || hasProviderNotes(providerNotes(detail)) || meatRows(detail.findings).length > 0;
}

export function shownTabs(detail: TabSource, groups: ReviewGroups, current: ReviewTab): ReviewTab[] {
  return REVIEW_TABS.filter((tab) => tab === current || hasContent(detail, groups, tab));
}

function blockerOf(row: ReviewRow): Blocker {
  const { key, title } = row.finding;
  if (isFixedInBilledCodes(row.finding)) return { key, row: BILLED_ROW, title, place: "billed", tab: BILLED_TAB, section: SECTIONS.billed };
  return { key, row: key, title, place: row.category, tab: BLOCKER_TABS[row.category], section: sectionOf(row) };
}

export function blockers(groups: ReviewGroups): Blocker[] {
  const items = BLOCKER_ORDER.flatMap((category) => groups[category].filter(needsDecision).map(blockerOf));
  return items.sort((a, b) => PLACE_ORDER.indexOf(a.place) - PLACE_ORDER.indexOf(b.place));
}

export function blockerCounts(items: Blocker[]): Record<ReviewTab, number> {
  const counts: Record<ReviewTab, number> = { overview: 0, cdi: 0, audit: 0, fix: 0 };
  for (const item of items) {
    counts[item.tab] += 1;
    if (item.place === "audit") counts.audit += 1;
  }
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
    attentionTone: (value === "overview" || value === "audit") && critical ? "bad" : "warn",
  }));
}
