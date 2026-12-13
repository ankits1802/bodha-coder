"use client";

import { useQueryParams, type QueryChanges } from "@/hooks/useQueryParams";
import type { Lane, LaneReason, LevelGroup, QueueQuery, QueueSort } from "@/lib/api/types";
import { isLane, isLaneReason, isLevelGroup } from "@/lib/labels";
import { PROJECT_PARAM } from "@/lib/paths";

export type AssignedFilter = "" | "me" | "none";

export interface QueueFilters {
  lane: Lane | undefined;
  reason: LaneReason | undefined;
  group: LevelGroup | undefined;
  search: string;
  providerId: string;
  batchId: string;
  assigned: AssignedFilter;
  overdue: boolean;
  longWait: boolean;
  sort: QueueSort;
  offset: number;
  projectId: string;
  query: QueueQuery;
  key: string;
  update: (changes: QueryChanges) => void;
}

const ON_VALUES = ["1", "true"];
const IMPACT: QueueSort = "impact";
const WAITING: LaneReason = "waiting_on_provider";

function assignedFrom(text: string | null): AssignedFilter {
  return text === "me" || text === "none" ? text : "";
}

function offsetFrom(text: string | null): number {
  const value = Number(text ?? "0");
  return Number.isInteger(value) && value > 0 ? value : 0;
}

export function useQueueFilters(): QueueFilters {
  const params = useQueryParams();
  const laneParam = params.get("lane");
  const reasonParam = params.get("reason");
  const lane = isLane(laneParam) ? laneParam : undefined;
  const reason = isLaneReason(reasonParam) ? reasonParam : undefined;
  const groupParam = params.get("group");
  const group = isLevelGroup(groupParam) ? groupParam : undefined;
  const search = params.get("search") ?? "";
  const providerId = params.get("provider_id") ?? "";
  const batchId = params.get("batch") ?? "";
  const assigned = assignedFrom(params.get("assigned"));
  const overdue = ON_VALUES.includes(params.get("overdue") ?? "");
  const longWait = reason === WAITING && ON_VALUES.includes(params.get("long_wait") ?? "");
  const sort: QueueSort = params.get("sort") === IMPACT ? IMPACT : "due";
  const offset = offsetFrom(params.get("offset"));
  const projectId = params.get(PROJECT_PARAM) ?? "";
  const query: QueueQuery = {
    lane,
    reason,
    group,
    search: search || undefined,
    provider_id: providerId || undefined,
    batch_id: batchId || undefined,
    assigned: assigned || undefined,
    overdue: overdue || undefined,
    long_wait: longWait || undefined,
    sort: sort === IMPACT ? IMPACT : undefined,
    project_id: projectId || undefined,
    offset: offset || undefined,
  };
  return {
    lane,
    reason,
    group,
    search,
    providerId,
    batchId,
    assigned,
    overdue,
    longWait,
    sort,
    offset,
    projectId,
    query,
    key: JSON.stringify(query),
    update: params.update,
  };
}
