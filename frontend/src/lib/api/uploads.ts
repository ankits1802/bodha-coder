import { request } from "./client";
import type { BatchPage, BatchRef, BatchVoidReason, FileDetail, FilePreview, PickerConfig, PickerSetup, Place, Provider, UploadLimits, UploadResult, VoidedBatch } from "./types";

export function getUploadLimits(): Promise<UploadLimits> {
  return request<UploadLimits>("/api/uploads/limits");
}

export async function getPickerConfig(): Promise<PickerConfig | null> {
  return (await request<PickerSetup>("/api/config/picker")).picker;
}

export function previewFiles(files: File[], projectId: string | null = null): Promise<FilePreview[]> {
  const form = new FormData();
  if (projectId) form.set("project_id", projectId);
  for (const file of files) form.append("files", file, file.name);
  return request<FilePreview[]>("/api/uploads/preview", { method: "POST", form });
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

export function voidBatch(batchId: string, reason: BatchVoidReason): Promise<VoidedBatch> {
  return request<VoidedBatch>(`/api/batches/${encodeURIComponent(batchId)}/void`, { body: { reason } });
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
