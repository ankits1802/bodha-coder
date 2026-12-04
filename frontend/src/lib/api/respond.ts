import { request, requestNothing } from "./client";
import type {
  CodeSent,
  DocumentLink,
  DraftBody,
  DraftSaved,
  LevelChangeBody,
  LevelChangeResult,
  ProviderRequests,
  ProviderToken,
  RespondLink,
  SignBody,
  SignedSet,
} from "./types";

function provider(providerToken: string) {
  return { bearer: providerToken } as const;
}

export function openProviderLink(token: string): Promise<RespondLink> {
  return request<RespondLink>("/api/respond/open", { body: { token }, auth: "none" });
}

export function sendProviderCode(token: string): Promise<CodeSent> {
  return request<CodeSent>("/api/respond/code", { body: { token }, auth: "none" });
}

export function verifyProviderCode(token: string, code: string, rememberDevice: boolean): Promise<ProviderToken> {
  return request<ProviderToken>("/api/respond/verify", {
    body: { token, code, remember_device: rememberDevice },
    auth: "none",
  });
}

export function renewProviderSession(providerToken: string): Promise<ProviderToken> {
  return request<ProviderToken>("/api/respond/renew", { method: "POST", auth: provider(providerToken) });
}

export function forgetProviderDevice(providerToken: string): Promise<void> {
  return requestNothing("/api/respond/device/forget", { method: "POST", auth: provider(providerToken) });
}

export function getProviderRequests(providerToken: string): Promise<ProviderRequests> {
  return request<ProviderRequests>("/api/respond", { auth: provider(providerToken) });
}

export function getProviderDocument(providerToken: string, requestId: string): Promise<DocumentLink> {
  return request<DocumentLink>(`/api/respond/requests/${encodeURIComponent(requestId)}/document`, {
    auth: provider(providerToken),
  });
}

export function saveProviderDraft(providerToken: string, requestId: string, body: DraftBody): Promise<DraftSaved> {
  return request<DraftSaved>(`/api/respond/requests/${encodeURIComponent(requestId)}/draft`, {
    method: "PUT",
    body,
    auth: provider(providerToken),
  });
}

export function signProviderRequests(providerToken: string, body: SignBody): Promise<SignedSet> {
  return request<SignedSet>("/api/respond", { body, auth: provider(providerToken) });
}

export function answerLevelChange(providerToken: string, body: LevelChangeBody): Promise<LevelChangeResult> {
  return request<LevelChangeResult>("/api/respond/level-change", { body, auth: provider(providerToken) });
}
