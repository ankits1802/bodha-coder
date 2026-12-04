import { request, requestFile, type DownloadedFile } from "./client";
import type { CopiedPatternDetail, CopiedTemplate, CopiedTextMonth, EmMix, FlaggedDays, InsightDays, NoteDay } from "./types";

const notePath = (noteId: string, suffix: string): string => `/api/notes/${encodeURIComponent(noteId)}${suffix}`;
const COPIED_TEXT = "/api/compliance/copied-text";
const patternPath = (clusterId: number, suffix = ""): string => `${COPIED_TEXT}/${encodeURIComponent(String(clusterId))}${suffix}`;

export function downloadDefensePacket(noteId: string): Promise<DownloadedFile> {
  return requestFile(notePath(noteId, "/defense-packet"));
}

export function downloadAuditPackage(noteId: string): Promise<DownloadedFile> {
  return requestFile(notePath(noteId, "/audit-package"), { method: "POST" });
}

export function getNoteDay(noteId: string): Promise<NoteDay> {
  return request<NoteDay>(notePath(noteId, "/day"));
}

export function getFlaggedDays(from: string, to: string): Promise<FlaggedDays> {
  return request<FlaggedDays>("/api/compliance/days", { query: { from, to } });
}

export function getCopiedText(month: string): Promise<CopiedTextMonth> {
  return request<CopiedTextMonth>(COPIED_TEXT, { query: { month } });
}

export function getCopiedPattern(clusterId: number, providerId: string): Promise<CopiedPatternDetail> {
  return request<CopiedPatternDetail>(patternPath(clusterId), { query: { provider_id: providerId } });
}

export function approveCopiedTemplate(clusterId: number): Promise<CopiedTemplate> {
  return request<CopiedTemplate>(patternPath(clusterId, "/template"), { method: "POST" });
}

export function getEmMix(days: InsightDays): Promise<EmMix> {
  return request<EmMix>("/api/insights/em-mix", { query: { days } });
}
