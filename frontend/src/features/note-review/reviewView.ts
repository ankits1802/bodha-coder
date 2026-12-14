import type { QueryChanges } from "@/hooks/useQueryParams";
import { HISTORY_OPEN } from "@/lib/paths";

export type ReviewTab = "overview" | "cdi" | "fix";

export const REVIEW_TABS: readonly ReviewTab[] = ["overview", "cdi", "fix"];

export const AUDIT_SECTION = "audit-readiness";

const AUDIT_LINKS: readonly string[] = ["audit", "risk"];

const OLD_TABS: Record<string, ReviewTab> = {
  codes: "overview",
  wording: "cdi",
  audit: "overview",
  risk: "overview",
  hcc: "cdi",
  history: "overview",
  questions: "fix",
};

const OLD_FILTERS: Record<string, ReviewTab> = {
  all: "overview",
  questions: "fix",
  changes: "overview",
  audit: "overview",
  risk: "overview",
  hcc: "cdi",
  guidance: "cdi",
};

export interface ReviewParams {
  filter: string | null;
  tab: string | null;
  history: string | null;
}

export interface ReviewView {
  tab: ReviewTab;
  history: boolean;
  anchor: string | null;
}

function isTab(value: string | null): value is ReviewTab {
  return value !== null && (REVIEW_TABS as readonly string[]).includes(value);
}

function lookup(table: Record<string, ReviewTab>, value: string | null): ReviewTab | undefined {
  return value !== null && Object.hasOwn(table, value) ? table[value] : undefined;
}

function anchorOf(value: string | null): string | null {
  return value !== null && AUDIT_LINKS.includes(value) ? AUDIT_SECTION : null;
}

function placed({ filter, tab }: ReviewParams): Pick<ReviewView, "tab" | "anchor"> {
  if (isTab(tab)) return { tab, anchor: null };
  const fromTab = lookup(OLD_TABS, tab);
  if (fromTab) return { tab: fromTab, anchor: anchorOf(tab) };
  const fromFilter = lookup(OLD_FILTERS, filter);
  return fromFilter ? { tab: fromFilter, anchor: anchorOf(filter) } : { tab: "overview", anchor: null };
}

export function reviewView(params: ReviewParams): ReviewView {
  return { ...placed(params), history: params.history === HISTORY_OPEN || params.tab === "history" };
}

function tabParam(tab: ReviewTab): string | null {
  return tab === "overview" ? null : tab;
}

export function tabChanges(view: Pick<ReviewView, "history">, tab: ReviewTab): QueryChanges {
  return { tab: tabParam(tab), filter: null, history: view.history ? HISTORY_OPEN : null };
}

export function historyChanges(view: Pick<ReviewView, "tab">, open: boolean): QueryChanges {
  return { tab: tabParam(view.tab), filter: null, history: open ? HISTORY_OPEN : null };
}
