import { request, requestFile, type DownloadedFile } from "./client";
import type {
  ApprovedNotes,
  AskBody,
  AssignedNotes,
  Choice,
  ComplianceDecision,
  ComplianceOutcome,
  DocumentLink,
  DocumentWords,
  NoteDetail,
  NoteLane,
  NotePayer,
  NoteState,
  OverrideChoice,
  PayerOption,
  QueuedNotes,
  RemindedNotes,
  ReopenedNotes,
  RequestCancelled,
  ReminderSent,
  RequestCreated,
  VoidedNotes,
} from "./types";

const notePath = (noteId: string, suffix = ""): string => `/api/notes/${encodeURIComponent(noteId)}${suffix}`;

export function getNote(noteId: string): Promise<NoteDetail> {
  return request<NoteDetail>(notePath(noteId));
}

export function getNoteState(noteId: string): Promise<NoteState> {
  return request<NoteState>(notePath(noteId, "/state"));
}

export function getNoteDocument(noteId: string): Promise<DocumentLink> {
  return request<DocumentLink>(notePath(noteId, "/document"));
}

export async function getNoteDocumentFile(noteId: string, signal?: AbortSignal): Promise<ArrayBuffer> {
  const { blob } = await requestFile(notePath(noteId, "/document/file"), { signal });
  return blob.arrayBuffer();
}

export function getNoteDocumentWords(noteId: string, signal?: AbortSignal): Promise<DocumentWords> {
  return request<DocumentWords>(notePath(noteId, "/document/words"), { signal });
}

export function downloadWordOriginal(noteId: string): Promise<DownloadedFile> {
  return requestFile(notePath(noteId, "/document/original"));
}

export function replaceNoteDocument(noteId: string, file: File): Promise<NoteState> {
  const form = new FormData();
  form.set("file", file, file.name);
  return request<NoteState>(notePath(noteId, "/document"), { method: "POST", form });
}

export function saveDecisions(
  noteId: string,
  choices: Record<string, Choice>,
  reasons: Record<string, OverrideChoice> = {},
  analysisId: string | null = null,
): Promise<NoteDetail> {
  return request<NoteDetail>(notePath(noteId, "/decisions"), { method: "PUT", body: { choices, reasons, analysis_id: analysisId } });
}

export function saveBilledCodes(noteId: string, codes: string, reason: OverrideChoice): Promise<NoteDetail> {
  return request<NoteDetail>(notePath(noteId, "/billed-codes"), { method: "PUT", body: { codes, reason } });
}

export function approveNote(noteId: string, claimVersion: string | null): Promise<NoteState> {
  return request<NoteState>(notePath(noteId, "/approve"), { body: { claim_version: claimVersion } });
}

export function approveNotes(noteIds: string[], readings: Record<string, string> = {}): Promise<ApprovedNotes> {
  return request<ApprovedNotes>("/api/notes/approve", { body: { note_ids: noteIds, readings } });
}

export function flagNote(noteId: string, reason: string): Promise<NoteLane> {
  return request<NoteLane>(notePath(noteId, "/flag"), { body: { reason } });
}

export function decideCompliance(
  noteId: string,
  decision: ComplianceDecision,
  reason: string | null,
  claimVersion: string | null,
): Promise<ComplianceOutcome> {
  return request<ComplianceOutcome>(notePath(noteId, "/compliance"), { body: { decision, reason, claim_version: claimVersion } });
}

export function getPayers(): Promise<PayerOption[]> {
  return request<PayerOption[]>("/api/payers");
}

export function setNotePayer(noteId: string, payer: string | null): Promise<NotePayer> {
  return request<NotePayer>(notePath(noteId, "/payer"), { method: "PUT", body: { payer } });
}

export function voidNotes(noteIds: string[], reason: string): Promise<VoidedNotes> {
  return request<VoidedNotes>("/api/notes/void", { body: { note_ids: noteIds, reason } });
}

export function restoreNote(noteId: string, reason: string): Promise<NoteState> {
  return request<NoteState>(notePath(noteId, "/restore"), { body: { reason } });
}

export function confirmSeparateVisits(noteId: string, otherNoteId: string, reason: string): Promise<NoteDetail> {
  return request<NoteDetail>(notePath(noteId, "/separate-visits"), { body: { other_note_id: otherNoteId, reason } });
}

export function assignNotes(noteIds: string[], userId: string | null): Promise<AssignedNotes> {
  return request<AssignedNotes>("/api/notes/assign", { body: { note_ids: noteIds, user_id: userId } });
}

export function changeVisitType(noteId: string, visitType: string): Promise<NoteState> {
  return request<NoteState>(notePath(noteId, "/visit-type"), { method: "PUT", body: { visit_type: visitType } });
}

export function cancelRequest(noteId: string, requestId?: string): Promise<RequestCancelled> {
  return request<RequestCancelled>(notePath(noteId, "/cancel-request"), { body: { request_id: requestId ?? null } });
}

export function reopenNote(noteId: string): Promise<NoteState> {
  return request<NoteState>(notePath(noteId, "/reopen"), { method: "POST" });
}

export function reopenNotes(noteIds: string[]): Promise<ReopenedNotes> {
  return request<ReopenedNotes>("/api/notes/reopen", { body: { note_ids: noteIds } });
}

export function retryFailedNotes(noteIds: string[] | null, projectId?: string): Promise<QueuedNotes> {
  return request<QueuedNotes>("/api/notes/retry", { body: { note_ids: noteIds, project_id: projectId ?? null } });
}

export function retryNote(noteId: string): Promise<NoteState> {
  return request<NoteState>(notePath(noteId, "/retry"), { method: "POST" });
}

export function askProvider(noteId: string, body: AskBody): Promise<RequestCreated> {
  return request<RequestCreated>(notePath(noteId, "/ask"), { body });
}

export function chooseFix(noteId: string, key: string, leftOut: boolean): Promise<NoteDetail> {
  return request<NoteDetail>(notePath(noteId, "/fixes"), { method: "PUT", body: { key, left_out: leftOut } });
}

export function remindProvider(noteId: string, extend = false, requestId?: string): Promise<ReminderSent> {
  return request<ReminderSent>(notePath(noteId, "/remind"), { body: { extend, request_id: requestId ?? null } });
}

export function remindNotes(noteIds: string[]): Promise<RemindedNotes> {
  return request<RemindedNotes>("/api/notes/remind", { body: { note_ids: noteIds } });
}

export function askAgain(noteId: string, requestId: string): Promise<RequestCreated> {
  return request<RequestCreated>(notePath(noteId, "/ask-again"), { body: { request_id: requestId } });
}
