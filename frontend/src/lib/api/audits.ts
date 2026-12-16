import { request, requestFile, type DownloadedFile } from "./client";
import type {
  AuditNotePage,
  AuditProject,
  AuditProjectDetail,
  AuditProjectReview,
  AuditProjects,
  CoderImport,
  FolderKind,
  NewAuditProject,
  ProjectFolders,
  ProjectRules,
  RuleDraft,
  RuleParams,
  VisitLevelPeriod,
  VisitLevelShares,
} from "./types";

export type AuditOutcome = "billed_higher" | "billed_lower" | "level_correct" | "all";

export interface AuditNoteFilters {
  outcome: AuditOutcome;
  code: string | null;
  rule: string | null;
}

export interface AuditNoteQuery extends AuditNoteFilters {
  offset: number;
  folder: string | null;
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
    query: { outcome: query.outcome, code: query.code, offset: query.offset || undefined, rule: query.rule, folder: query.folder },
  });
}

export function getAuditNoteFolders(projectId: string, filters: AuditNoteFilters, by: FolderKind): Promise<ProjectFolders> {
  return request<ProjectFolders>(`${projectPath(projectId)}/notes/folders`, {
    query: { outcome: filters.outcome, code: filters.code, rule: filters.rule, by: by === "week" ? by : undefined },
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

function rulePath(projectId: string, ruleId: string): string {
  return `${projectPath(projectId)}/rules/${encodeURIComponent(ruleId)}`;
}

export function getProjectRules(projectId: string): Promise<ProjectRules> {
  return request<ProjectRules>(`${projectPath(projectId)}/rules`);
}

export function draftProjectRules(projectId: string, text: string): Promise<RuleDraft> {
  return request<RuleDraft>(`${projectPath(projectId)}/rules/draft`, { body: { text } });
}

export function approveProjectRule(projectId: string, ruleId: string): Promise<ProjectRules> {
  return request<ProjectRules>(`${rulePath(projectId, ruleId)}/approve`, { method: "POST" });
}

export function editProjectRule(projectId: string, ruleId: string, params: RuleParams): Promise<ProjectRules> {
  return request<ProjectRules>(rulePath(projectId, ruleId), { method: "PUT", body: params });
}

export function removeProjectRule(projectId: string, ruleId: string): Promise<ProjectRules> {
  return request<ProjectRules>(rulePath(projectId, ruleId), { method: "DELETE" });
}

export function includeProjectRule(projectId: string, ruleId: string): Promise<ProjectRules> {
  return request<ProjectRules>(`${rulePath(projectId, ruleId)}/include`, { method: "POST" });
}

export function excludeProjectRule(projectId: string, ruleId: string): Promise<ProjectRules> {
  return request<ProjectRules>(`${rulePath(projectId, ruleId)}/exclude`, { method: "POST" });
}

export function getVisitLevels(period: VisitLevelPeriod, value: string | null): Promise<VisitLevelShares> {
  return request<VisitLevelShares>("/api/insights/visit-levels", { query: { period, value } });
}
