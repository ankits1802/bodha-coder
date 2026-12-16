import { request, requestNothing } from "./client";
import type {
  ComplianceList,
  FlaggedNotes,
  QueueBatch,
  QueueFolderQuery,
  QueueFolders,
  QueuePage,
  QueueQuery,
  QueueViewBody,
  QueueViews,
  SavedView,
  TodayFigures,
  TodaySummary,
} from "./types";

export function getToday(): Promise<TodaySummary> {
  return request<TodaySummary>("/api/today");
}

export function getTodayFigures(): Promise<TodayFigures> {
  return request<TodayFigures>("/api/today/figures");
}

export function getQueue(query: QueueQuery): Promise<QueuePage> {
  return request<QueuePage>("/api/notes", { query: { ...query } });
}

export function getQueueBatches(query: Omit<QueueQuery, "batch" | "offset">): Promise<QueueBatch[]> {
  return request<QueueBatch[]>("/api/notes/batches", { query: { ...query } });
}

export function getQueueFolders(query: QueueFolderQuery): Promise<QueueFolders> {
  return request<QueueFolders>("/api/notes/folders", { query: { ...query } });
}

export function getCompliance(): Promise<ComplianceList> {
  return request<ComplianceList>("/api/compliance");
}

export function getFlaggedNotes(providerId: string, month: string): Promise<FlaggedNotes> {
  return request<FlaggedNotes>(`/api/compliance/providers/${encodeURIComponent(providerId)}/flagged`, { query: { month } });
}

export function getQueueViews(): Promise<QueueViews> {
  return request<QueueViews>("/api/queue-views");
}

export function saveQueueView(body: QueueViewBody): Promise<SavedView> {
  return request<SavedView>("/api/queue-views", { body });
}

export function deleteQueueView(viewId: string): Promise<void> {
  return requestNothing(`/api/queue-views/${encodeURIComponent(viewId)}`, { method: "DELETE" });
}
