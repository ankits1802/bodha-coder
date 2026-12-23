import { request } from "./client";
import type { SpecialtyDraft, SpecialtyList, SpecialtyListInput, SpecialtySummary } from "./types";

const LISTS = "/api/practice/specialty-lists";
const listPath = (key: string, action = ""): string => `${LISTS}/${encodeURIComponent(key)}${action}`;

export function getSpecialtySummaries(): Promise<SpecialtySummary[]> {
  return request<SpecialtySummary[]>(LISTS);
}

export function getSpecialtyList(key: string, providerId: string | null): Promise<SpecialtyList> {
  return request<SpecialtyList>(listPath(key), { query: { provider_id: providerId } });
}

export function saveSpecialtyList(key: string, list: SpecialtyListInput): Promise<SpecialtyList> {
  return request<SpecialtyList>(listPath(key), { method: "PUT", body: list });
}

export function restoreSpecialtyList(key: string, providerId: string | null, revision: number): Promise<SpecialtyList> {
  return request<SpecialtyList>(listPath(key, "/restore"), { body: { provider_id: providerId, revision } });
}

export function draftSpecialtyRules(text: string): Promise<SpecialtyDraft> {
  return request<SpecialtyDraft>(`${LISTS}/draft`, { body: { text } });
}
