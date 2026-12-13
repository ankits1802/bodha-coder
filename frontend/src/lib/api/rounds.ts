import { request } from "./client";
import type { GroupRound, RoundApproved, SampledGroup, SampleResult } from "./types";

export function getGroupRound(group: SampledGroup, projectId?: string): Promise<GroupRound> {
  return request<GroupRound>(`/api/rounds/${encodeURIComponent(group)}`, { query: { project_id: projectId } });
}

export function drawRound(group: SampledGroup, projectId?: string): Promise<GroupRound> {
  return request<GroupRound>("/api/rounds", { body: { level_group: group, project_id: projectId ?? null } });
}

export function checkSample(roundId: string, noteId: string, result: SampleResult): Promise<GroupRound> {
  return request<GroupRound>(`/api/rounds/${encodeURIComponent(roundId)}/samples/${encodeURIComponent(noteId)}`, { body: { result } });
}

export function approveRound(roundId: string): Promise<RoundApproved> {
  return request<RoundApproved>(`/api/rounds/${encodeURIComponent(roundId)}/approve`, { method: "POST" });
}
