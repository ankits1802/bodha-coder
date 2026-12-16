"use client";

import { useQueryParams, type QueryChanges } from "@/hooks/useQueryParams";
import type { FolderKind, Lane, LaneReason, LevelGroup, QueueQuery, QueueSort } from "@/lib/api/types";
import { isLane, isLaneReason } from "@/lib/labels";
import { BATCH_PARAM, FOLDER_PARAM, FOLDERS_PARAM, PROJECT_PARAM } from "@/lib/paths";
import { placeFrom, type QueuePlace } from "@/lib/queuePlace";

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
  place: QueuePlace;
  listQuery: BatchListQuery;
  query: QueueQuery;
  key: string;
  update: (changes: QueryChanges) => void;
}

function assignedFrom(text: string | undefined): AssignedFilter {
  return text === "me" || text === "none" ? text : "";
}

export function groupingFrom(text: string | null): QueueGrouping {
  return QUEUE_GROUPINGS.find((grouping) => grouping === text) ?? "month";
}

export function useQueueFilters(): QueueFilters {
  const params = useQueryParams();
  const laneParam = params.get("lane");
  const reasonParam = params.get("reason");
  const lane = isLane(laneParam) ? laneParam : undefined;
  const reason = isLaneReason(reasonParam) ? reasonParam : undefined;
  const place = placeFrom(params, reason);
  const search = params.get("search") ?? "";
  const batchId = params.get(BATCH_PARAM) ?? "";
  const grouping = groupingFrom(params.get(FOLDERS_PARAM));
  const folderId = grouping === "upload" ? "" : (params.get(FOLDER_PARAM) ?? "");
  const projectId = params.get(PROJECT_PARAM) ?? "";
  const listQuery: BatchListQuery = {
    lane,
    reason,
    group: place.group,
    search: search || undefined,
    provider_id: place.provider_id,
    assigned: place.assigned,
    overdue: place.overdue,
    long_wait: place.long_wait,
    sort: place.sort,
    project_id: projectId || undefined,
  };
  const query: QueueQuery = { ...listQuery, batch: batchId || undefined, folder: folderId || undefined, offset: place.offset };
  return {
    lane,
    reason,
    group: place.group,
    search,
    providerId: place.provider_id ?? "",
    batchId,
    grouping,
    folderId,
    assigned: assignedFrom(place.assigned),
    overdue: place.overdue ?? false,
    longWait: place.long_wait ?? false,
    sort: place.sort ?? "due",
    offset: place.offset ?? 0,
    projectId,
    place,
    listQuery,
    query,
    key: JSON.stringify({ ...query, grouping }),
    update: params.update,
  };
}
