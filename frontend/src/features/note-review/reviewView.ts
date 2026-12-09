import type { QueryChanges } from "@/hooks/useQueryParams";
import { HISTORY_OPEN } from "@/lib/paths";

export type ReviewTab = "overview" | "cdi" | "audit" | "questions";

export const REVIEW_TABS: readonly ReviewTab[] = ["overview", "cdi", "audit", "questions"];

const OLD_TABS: Record<string, ReviewTab> = {
  codes: "overview",
  wording: "cdi",
  risk: "audit",
  hcc: "overview",
  history: "overview",
};

const OLD_FILTERS: Record<string, ReviewTab> = {
  all: "overview",
  questions: "questions",
  changes: "overview",
  audit: "audit",
  risk: "audit",
  hcc: "overview",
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

export function reviewView({ filter, tab, history }: ReviewParams): ReviewView {
  return {
    tab: isTab(tab) ? tab : (lookup(OLD_TABS, tab) ?? lookup(OLD_FILTERS, filter) ?? "overview"),
    history: history === HISTORY_OPEN || tab === "history",
  };
}

function tabParam(tab: ReviewTab): string | null {
  return tab === "overview" ? null : tab;
}

export function tabChanges(view: ReviewView, tab: ReviewTab): QueryChanges {
  return { tab: tabParam(tab), filter: null, history: view.history ? HISTORY_OPEN : null };
}

export function historyChanges(view: ReviewView, open: boolean): QueryChanges {
  return { tab: tabParam(view.tab), filter: null, history: open ? HISTORY_OPEN : null };
}
