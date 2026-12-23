import type { QueryChanges } from "@/hooks/useQueryParams";
import type { QueueViewFilters, QueueViews } from "@/lib/api/types";
import { LANE_VIEWS, type LaneViewKey } from "@/lib/labels";
import { BATCH_PARAM, FOLDER_PARAM, FOLDERS_PARAM } from "@/lib/paths";
import { QUEUE_TEXT } from "./strings";
import type { QueueFilters, QueueGrouping } from "./useQueueFilters";

export type LaneChoice = LaneViewKey | "all";

export interface ViewChoice {
  value: string;
  label: string;
  filters: QueueViewFilters;
}

const SAVED_PREFIX = "saved:";

export function currentFilters(filters: QueueFilters): QueueViewFilters {
  return {
    lane: filters.lane ?? null,
    reason: filters.reason ?? null,
    assigned: filters.assigned || null,
    provider_id: filters.providerId || null,
    batch: filters.batchId || null,
    group: filters.group || null,
    overdue: filters.overdue,
    long_wait: filters.longWait,
    sort: filters.sort,
  };
}

export function sameFilters(first: QueueViewFilters, second: QueueViewFilters): boolean {
  return (
    first.lane === second.lane &&
    first.reason === second.reason &&
    first.assigned === second.assigned &&
    first.provider_id === second.provider_id &&
    first.batch === second.batch &&
    first.group === second.group &&
    first.overdue === second.overdue &&
    first.long_wait === second.long_wait &&
    first.sort === second.sort
  );
}

export function viewChanges(filters: QueueViewFilters): QueryChanges {
  return {
    lane: filters.lane,
    reason: filters.reason,
    assigned: filters.assigned,
    provider_id: filters.provider_id,
    overdue: filters.overdue ? "1" : null,
    sort: filters.sort === "impact" ? "impact" : null,
    batch: filters.batch,
    group: filters.group,
    long_wait: filters.long_wait ? "1" : null,
    offset: null,
  };
}

export function viewChoices(views: QueueViews): ViewChoice[] {
  return [
    ...views.builtin.map((view) => ({ value: view.key, label: QUEUE_TEXT.views.builtin[view.key], filters: view.filters })),
    ...views.saved.map((view) => ({ value: `${SAVED_PREFIX}${view.id}`, label: view.name, filters: view.filters })),
  ];
}

export function matchingView(choices: ViewChoice[], current: QueueViewFilters): string | null {
  return choices.find((choice) => sameFilters(choice.filters, current))?.value ?? null;
}

export function laneChoice(filters: Pick<QueueFilters, "lane" | "reason">): LaneChoice | null {
  if (!filters.lane) return "all";
  const view = LANE_VIEWS.find((item) => item.lane === filters.lane && (item.reason === null || item.reason === filters.reason));
  return view ? view.key : null;
}

export function laneChanges(choice: LaneChoice): QueryChanges {
  const view = LANE_VIEWS.find((item) => item.key === choice);
  return { lane: view?.lane ?? null, reason: view?.reason ?? null, long_wait: null, offset: null };
}

export function groupingChanges(grouping: QueueGrouping): QueryChanges {
  return { [FOLDERS_PARAM]: grouping, [BATCH_PARAM]: null, [FOLDER_PARAM]: null, offset: null };
}
