import type { QueryChanges } from "@/hooks/useQueryParams";
import { HISTORY_OPEN } from "@/lib/paths";
import { REVIEW_FILTERS, type ReviewFilter } from "./reviewList";

const OLD_LINKS: Record<string, ReviewFilter> = {
  codes: "changes",
  questions: "questions",
  wording: "guidance",
  audit: "audit",
  risk: "audit",
  hcc: "hcc",
  history: "all",
};

export interface ReviewParams {
  filter: string | null;
  tab: string | null;
  history: string | null;
}

export interface ReviewView {
  filter: ReviewFilter;
  history: boolean;
}

function isFilter(value: string | null): value is ReviewFilter {
  return value !== null && (REVIEW_FILTERS as readonly string[]).includes(value);
}

function oldLink(value: string | null): ReviewFilter | undefined {
  return value !== null && Object.hasOwn(OLD_LINKS, value) ? OLD_LINKS[value] : undefined;
}

export function reviewView({ filter, tab, history }: ReviewParams): ReviewView {
  return {
    filter: isFilter(filter) ? filter : (oldLink(filter) ?? oldLink(tab) ?? "all"),
    history: history === HISTORY_OPEN || tab === "history",
  };
}

function filterParam(filter: ReviewFilter): string | null {
  return filter === "all" ? null : filter;
}

export function filterChanges(view: ReviewView, filter: ReviewFilter): QueryChanges {
  return { filter: filterParam(filter), tab: null, history: view.history ? HISTORY_OPEN : null };
}

export function historyChanges(view: ReviewView, open: boolean): QueryChanges {
  return { filter: filterParam(view.filter), tab: null, history: open ? HISTORY_OPEN : null };
}
