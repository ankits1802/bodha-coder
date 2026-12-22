import { request } from "./client";
import type { BatchPage, BatchRef, BatchVoidPreview, BatchVoidReason, FileDetail, FilePreview, PickerConfig, PickerSetup, Place, Provider, SpecialtyOption, UploadLimits, UploadResult, VoidedBatch } from "./types";

export type BatchKind = "run" | "upload";

export interface BatchTarget {
  kind: BatchKind;
  id: string;
}

const BATCH_ROOTS: Record<BatchKind, string> = { run: "/api/upload-runs", upload: "/api/batches" };

function batchPath(target: BatchTarget): string {
  return `${BATCH_ROOTS[target.kind]}/${encodeURIComponent(target.id)}`;
}

export function getUploadLimits(): Promise<UploadLimits> {
  return request<UploadLimits>("/api/uploads/limits");
}

export async function getPickerConfig(): Promise<PickerConfig | null> {
  return (await request<PickerSetup>("/api/config/picker")).picker;
}

export function previewFiles(files: File[], projectId: string | null = null, signal?: AbortSignal): Promise<FilePreview[]> {
  const form = new FormData();
  if (projectId) form.set("project_id", projectId);
  for (const file of files) form.append("files", file, file.name);
  return request<FilePreview[]>("/api/uploads/preview", { method: "POST", form, signal });
}

export function buildUploadForm(visitType: string, files: File[], details: FileDetail[], run: string | null = null, projectId: string | null = null): FormData {
  const form = new FormData();
  form.set("visit_type", visitType);
  form.set("details", JSON.stringify(details));
  if (run) form.set("upload_run", run);
  if (projectId) form.set("project_id", projectId);
  for (const file of files) form.append("files", file, file.name);
  return form;
}

export function uploadNotes(form: FormData): Promise<UploadResult> {
  return request<UploadResult>("/api/uploads", { method: "POST", form });
}

export function getUploadHistory(offset: number): Promise<BatchPage> {
  return request<BatchPage>("/api/batches", { query: { offset } });
}

export function voidBatch(target: BatchTarget, reason: BatchVoidReason): Promise<VoidedBatch> {
  return request<VoidedBatch>(`${batchPath(target)}/void`, { body: { reason } });
}

export function getVoidPreview(target: BatchTarget): Promise<BatchVoidPreview> {
  return request<BatchVoidPreview>(`${batchPath(target)}/void-preview`);
}

export function renameBatch(batchId: string, name: string): Promise<BatchRef> {
  return request<BatchRef>(`/api/batches/${encodeURIComponent(batchId)}`, { method: "PATCH", body: { name } });
}

export function getProviders(): Promise<Provider[]> {
  return request<Provider[]>("/api/providers");
}

export function getPlaces(): Promise<Place[]> {
  return request<Place[]>("/api/places");
}

export function getSpecialties(): Promise<SpecialtyOption[]> {
  return request<SpecialtyOption[]>("/api/specialties");
}
