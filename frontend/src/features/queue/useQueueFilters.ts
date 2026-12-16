"use client";

import { useEffect } from "react";
import { useQueryParams, type QueryChanges } from "@/hooks/useQueryParams";
import type { FolderKind, Lane, LaneReason, LevelGroup, QueueListQuery, QueueQuery, QueueSort } from "@/lib/api/types";
import { isLane, isLaneReason } from "@/lib/labels";
import { BATCH_PARAM, FOLDER_PARAM, FOLDERS_PARAM, PROJECT_PARAM } from "@/lib/paths";
import { placeFrom, type QueuePlace } from "@/lib/queuePlace";
import { holdQueueSearch, searchTag, useQueueSearch } from "@/lib/queueSearch";

export type AssignedFilter = "" | "me" | "none";
export type BatchListQuery = QueueListQuery;
export type QueueGrouping = FolderKind | "upload";
export const QUEUE_GROUPINGS: readonly QueueGrouping[] = ["month", "week", "upload"];

export interface QueueFilters {
  lane: Lane | undefined;
  reason: LaneReason | undefined;
  group: LevelGroup | undefined;
  search: string;
  searchTag: string;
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
  find: (text: string) => void;
}

const LEGACY_SEARCH_PARAM = "search";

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
  const typed = useQueueSearch();
  const legacy = params.get(LEGACY_SEARCH_PARAM) !== null;
  const { update } = params;
  const batchId = params.get(BATCH_PARAM) ?? "";
  const grouping = groupingFrom(params.get(FOLDERS_PARAM));
  const folderId = grouping === "upload" ? "" : (params.get(FOLDER_PARAM) ?? "");
  const projectId = params.get(PROJECT_PARAM) ?? "";
  const listQuery: BatchListQuery = {
    lane,
    reason,
    group: place.group,
    provider_id: place.provider_id,
    assigned: place.assigned,
    overdue: place.overdue,
    long_wait: place.long_wait,
    sort: place.sort,
    project_id: projectId || undefined,
  };
  const query: QueueQuery = { ...listQuery, batch: batchId || undefined, folder: folderId || undefined, offset: place.offset };

  useEffect(() => {
    if (legacy) update({ [LEGACY_SEARCH_PARAM]: null });
  }, [legacy, update]);

  return {
    lane,
    reason,
    group: place.group,
    search: typed.text,
    searchTag: searchTag(typed),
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
    key: `${JSON.stringify({ ...query, grouping })}${searchTag(typed)}`,
    update,
    find: (text) => {
      holdQueueSearch(text);
      if (place.offset) update({ offset: null });
    },
  };
}
