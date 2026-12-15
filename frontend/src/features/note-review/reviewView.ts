import type { QueryChanges } from "@/hooks/useQueryParams";
import { HISTORY_OPEN } from "@/lib/paths";

export type ReviewTab = "overview" | "cdi" | "audit" | "fix";

export const REVIEW_TABS: readonly ReviewTab[] = ["overview", "cdi", "audit", "fix"];

export const AUDIT_SECTION = "audit-readiness";

const OLD_TABS: Record<string, ReviewTab> = {
  codes: "overview",
  wording: "cdi",
  risk: "audit",
  hcc: "cdi",
  history: "overview",
  questions: "fix",
};

const OLD_FILTERS: Record<string, ReviewTab> = {
  all: "overview",
  questions: "fix",
  changes: "overview",
  audit: "audit",
  risk: "audit",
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
}

function isTab(value: string | null): value is ReviewTab {
  return value !== null && (REVIEW_TABS as readonly string[]).includes(value);
}

function lookup(table: Record<string, ReviewTab>, value: string | null): ReviewTab | undefined {
  return value !== null && Object.hasOwn(table, value) ? table[value] : undefined;
}

function placed({ filter, tab }: ReviewParams): ReviewTab {
  if (isTab(tab)) return tab;
  return lookup(OLD_TABS, tab) ?? lookup(OLD_FILTERS, filter) ?? "overview";
}

export function reviewView(params: ReviewParams): ReviewView {
  return { tab: placed(params), history: params.history === HISTORY_OPEN || params.tab === "history" };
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
