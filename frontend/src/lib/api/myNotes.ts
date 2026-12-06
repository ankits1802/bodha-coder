import { request, requestFile } from "./client";
import { ApiError } from "./errors";
import type {
  DocumentLink,
  DocumentWords,
  DraftBody,
  DraftSaved,
  LevelChangeBody,
  LevelChangeResult,
  MyNotes,
  ProviderRequests,
  SignBody,
  SignatureDraftBody,
  SignatureView,
  SignedSet,
} from "./types";

const BASE = "/api/my-notes";

function requestPath(requestId: string, tail: string): string {
  return `${BASE}/requests/${encodeURIComponent(requestId)}/${tail}`;
}

export function getMyNotes(): Promise<MyNotes> {
  return request<MyNotes>(BASE);
}

const NOT_FOUND = 404;

export async function getMyNote(noteId: string): Promise<ProviderRequests | null> {
  try {
    return await request<ProviderRequests>(`${BASE}/notes/${encodeURIComponent(noteId)}`);
  } catch (error) {
    if (error instanceof ApiError && error.status === NOT_FOUND) return null;
    throw error;
  }
}

export async function getMyNoteDocumentFile(noteId: string, signal?: AbortSignal): Promise<ArrayBuffer> {
  const { blob } = await requestFile(`${BASE}/notes/${encodeURIComponent(noteId)}/document/file`, { signal });
  return blob.arrayBuffer();
}

export function getMyNoteDocumentWords(noteId: string, signal?: AbortSignal): Promise<DocumentWords> {
  return request<DocumentWords>(`${BASE}/notes/${encodeURIComponent(noteId)}/document/words`, { signal });
}

export function getMyNoteDocument(requestId: string): Promise<DocumentLink> {
  return request<DocumentLink>(requestPath(requestId, "document"));
}

export function saveMyNoteDraft(requestId: string, body: DraftBody): Promise<DraftSaved> {
  return request<DraftSaved>(requestPath(requestId, "draft"), { method: "PUT", body });
}

export function signMyNotes(body: SignBody): Promise<SignedSet> {
  return request<SignedSet>(`${BASE}/sign`, { body });
}

export function answerMyLevel(body: LevelChangeBody): Promise<LevelChangeResult> {
  return request<LevelChangeResult>(`${BASE}/level-change`, { body });
}

export function draftMySignature(body: SignatureDraftBody): Promise<SignatureView> {
  return request<SignatureView>(`${BASE}/signature/drafts`, { body });
}
