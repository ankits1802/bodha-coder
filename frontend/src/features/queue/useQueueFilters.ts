"use client";

import { useQueryParams, type QueryChanges } from "@/hooks/useQueryParams";
import type { FolderKind, Lane, LaneReason, LevelGroup, QueueQuery, QueueSort } from "@/lib/api/types";
import { isLane, isLaneReason, isLevelGroup } from "@/lib/labels";
import { BATCH_PARAM, FOLDER_PARAM, FOLDERS_PARAM, PROJECT_PARAM } from "@/lib/paths";

export type AssignedFilter = "" | "me" | "none";
export type BatchListQuery = Omit<QueueQuery, "batch" | "folder" | "offset">;
export type QueueGrouping = FolderKind | "upload";
export const QUEUE_GROUPINGS: readonly QueueGrouping[] = ["month", "week", "upload"];

export interface QueueFilters {
  lane: Lane | undefined;
  reason: LaneReason | undefined;
  group: LevelGroup | undefined;
  search: string;
  providerId: string;
  batchId: string;
  grouping: QueueGrouping;
  folderId: string;
  assigned: AssignedFilter;
  overdue: boolean;
  longWait: boolean;
  sort: QueueSort;
  offset: number;
  projectId: string;
  listQuery: BatchListQuery;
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

export function groupingFrom(text: string | null): QueueGrouping {
  return QUEUE_GROUPINGS.find((grouping) => grouping === text) ?? "month";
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
  const batchId = params.get(BATCH_PARAM) ?? "";
  const grouping = groupingFrom(params.get(FOLDERS_PARAM));
  const folderId = grouping === "upload" ? "" : (params.get(FOLDER_PARAM) ?? "");
  const assigned = assignedFrom(params.get("assigned"));
  const overdue = ON_VALUES.includes(params.get("overdue") ?? "");
  const longWait = reason === WAITING && ON_VALUES.includes(params.get("long_wait") ?? "");
  const sort: QueueSort = params.get("sort") === IMPACT ? IMPACT : "due";
  const offset = offsetFrom(params.get("offset"));
  const projectId = params.get(PROJECT_PARAM) ?? "";
  const listQuery: BatchListQuery = {
    lane,
    reason,
    group,
    search: search || undefined,
    provider_id: providerId || undefined,
    assigned: assigned || undefined,
    overdue: overdue || undefined,
    long_wait: longWait || undefined,
    sort: sort === IMPACT ? IMPACT : undefined,
    project_id: projectId || undefined,
  };
  const query: QueueQuery = { ...listQuery, batch: batchId || undefined, folder: folderId || undefined, offset: offset || undefined };
  return {
    lane,
    reason,
    group,
    search,
    providerId,
    batchId,
    grouping,
    folderId,
    assigned,
    overdue,
    longWait,
    sort,
    offset,
    projectId,
    listQuery,
    query,
    key: JSON.stringify({ ...query, grouping }),
    update: params.update,
  };
}
