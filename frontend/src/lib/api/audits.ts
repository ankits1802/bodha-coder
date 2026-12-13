import { request, requestFile, type DownloadedFile } from "./client";
import type {
  AuditNotePage,
  AuditProject,
  AuditProjectDetail,
  AuditProjectReview,
  AuditProjects,
  CoderImport,
  NewAuditProject,
  VisitLevelPeriod,
  VisitLevelShares,
} from "./types";

export type AuditOutcome = "billed_higher" | "billed_lower" | "level_correct" | "all";

export interface AuditNoteQuery {
  outcome: AuditOutcome;
  code: string | null;
  offset: number;
}

function projectPath(projectId: string): string {
  return `/api/audits/${encodeURIComponent(projectId)}`;
}

export function getAuditProjects(): Promise<AuditProjects> {
  return request<AuditProjects>("/api/audits");
}

export function createAuditProject(body: NewAuditProject): Promise<AuditProject> {
  return request<AuditProject>("/api/audits", { body });
}

export function getAuditProject(projectId: string): Promise<AuditProjectDetail> {
  return request<AuditProjectDetail>(projectPath(projectId));
}

export function getAuditProjectReview(projectId: string): Promise<AuditProjectReview> {
  return request<AuditProjectReview>(`${projectPath(projectId)}/review`);
}

export function closeAuditProject(projectId: string): Promise<AuditProject> {
  return request<AuditProject>(`${projectPath(projectId)}/close`, { method: "POST" });
}

export function getAuditNotes(projectId: string, query: AuditNoteQuery): Promise<AuditNotePage> {
  return request<AuditNotePage>(`${projectPath(projectId)}/notes`, {
    query: { outcome: query.outcome, code: query.code, offset: query.offset || undefined },
  });
}

export function downloadAuditReport(projectId: string): Promise<DownloadedFile> {
  return requestFile(`${projectPath(projectId)}/report`);
}

export function importCoderLevels(projectId: string, file: File): Promise<CoderImport> {
  const form = new FormData();
  form.append("file", file, file.name);
  return request<CoderImport>(`${projectPath(projectId)}/coder-levels`, { method: "POST", form });
}

export function getVisitLevels(period: VisitLevelPeriod, value: string | null): Promise<VisitLevelShares> {
  return request<VisitLevelShares>("/api/insights/visit-levels", { query: { period, value } });
}
