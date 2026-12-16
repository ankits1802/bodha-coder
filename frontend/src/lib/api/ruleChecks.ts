import { request } from "./client";
import type { RuleCheckEstimate, RuleCheckProgress, ShownRuleCheckEstimate } from "./types";

function checksPath(projectId: string): string {
  return `/api/audits/${encodeURIComponent(projectId)}/rules/checks`;
}

export function getRuleChecks(projectId: string): Promise<RuleCheckProgress> {
  return request<RuleCheckProgress>(checksPath(projectId));
}

export function estimateRuleChecks(projectId: string): Promise<RuleCheckEstimate> {
  return request<RuleCheckEstimate>(`${checksPath(projectId)}/estimate`, { method: "POST" });
}

export function startRuleChecks(projectId: string, shown: ShownRuleCheckEstimate): Promise<RuleCheckProgress> {
  return request<RuleCheckProgress>(checksPath(projectId), { body: shown });
}
