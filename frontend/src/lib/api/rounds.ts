import { request } from "./client";
import type { GroupRound, RoundApproved, SampledGroup } from "./types";

export function getGroupRound(group: SampledGroup): Promise<GroupRound> {
  return request<GroupRound>(`/api/rounds/${encodeURIComponent(group)}`);
}

export function drawRound(group: SampledGroup): Promise<GroupRound> {
  return request<GroupRound>("/api/rounds", { body: { level_group: group } });
}

export function checkSample(roundId: string, noteId: string, agreed: boolean): Promise<GroupRound> {
  return request<GroupRound>(`/api/rounds/${encodeURIComponent(roundId)}/samples/${encodeURIComponent(noteId)}`, { body: { agreed } });
}

export function approveRound(roundId: string): Promise<RoundApproved> {
  return request<RoundApproved>(`/api/rounds/${encodeURIComponent(roundId)}/approve`, { method: "POST" });
}
