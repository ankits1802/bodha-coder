import { request, requestNothing } from "./client";
import type {
  ComplianceList,
  FlaggedNotes,
  QueueBatch,
  QueueFolderQuery,
  QueueFolders,
  QueueListQuery,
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

export function getTodayCounts(): Promise<TodaySummary> {
  return request<TodaySummary>("/api/today", { query: { notes: false } });
}

export function getTodayFigures(): Promise<TodayFigures> {
  return request<TodayFigures>("/api/today/figures");
}

function listing<T>(path: string, query: QueueQuery | QueueFolderQuery, search: string): Promise<T> {
  return search ? request<T>(`${path}/search`, { body: { ...query, search } }) : request<T>(path, { query: { ...query } });
}

export function getQueue(query: QueueQuery, search = ""): Promise<QueuePage> {
  return listing<QueuePage>("/api/notes", query, search);
}

export function getQueueBatches(query: QueueListQuery, search = ""): Promise<QueueBatch[]> {
  return listing<QueueBatch[]>("/api/notes/batches", query, search);
}

export function getQueueFolders(query: QueueFolderQuery, search = ""): Promise<QueueFolders> {
  return listing<QueueFolders>("/api/notes/folders", query, search);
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
