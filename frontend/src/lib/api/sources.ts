import { request, requestFile, type DownloadedFile } from "./client";
import type { FilePreview, PlacedParts, SourceDetail, SourceRow, UploadResult } from "./types";

const ROOT = "/api/sources";

function sourcePath(sourceId: string, tail = ""): string {
  return `${ROOT}/${encodeURIComponent(sourceId)}${tail}`;
}

export function holdFile(file: File, projectId: string | null): Promise<SourceDetail> {
  const form = new FormData();
  form.set("file", file, file.name);
  if (projectId) form.set("project_id", projectId);
  return request<SourceDetail>(ROOT, { method: "POST", form });
}

export function getSources(projectId: string | null): Promise<SourceRow[]> {
  return request<SourceRow[]>(ROOT, { query: { project_id: projectId ?? undefined } });
}

export function getSource(sourceId: string): Promise<SourceDetail> {
  return request<SourceDetail>(sourcePath(sourceId));
}

export function downloadSource(sourceId: string): Promise<DownloadedFile> {
  return requestFile(sourcePath(sourceId, "/document"));
}

export async function getSourceDocument(sourceId: string, signal: AbortSignal): Promise<ArrayBuffer> {
  const { blob } = await requestFile(sourcePath(sourceId, "/document"), { signal });
  return blob.arrayBuffer();
}

export function splitSource(sourceId: string, notes: number[][], revision: number): Promise<SourceDetail> {
  return request<SourceDetail>(sourcePath(sourceId, "/split"), { body: { notes, revision } });
}

export function keepSourceWhole(sourceId: string, revision: number): Promise<SourceDetail> {
  return request<SourceDetail>(sourcePath(sourceId, "/whole"), { body: { revision } });
}

export function removeSource(sourceId: string): Promise<void> {
  return request<void>(sourcePath(sourceId, "/remove"), { method: "POST" });
}

export function previewParts(sourceId: string, partIds: string[], signal?: AbortSignal): Promise<FilePreview[]> {
  return request<FilePreview[]>(sourcePath(sourceId, "/preview"), { body: { part_ids: partIds }, signal });
}

export function placeParts(sourceId: string, body: PlacedParts): Promise<UploadResult> {
  return request<UploadResult>(sourcePath(sourceId, "/notes"), { body });
}
