"use client";

import { useState } from "react";
import { useSignatureGate, type SignatureGate } from "@/components/shared/signature/useSignatureGate";
import { useAction } from "@/hooks/useAction";
import { showToast } from "@/components/shared/toast/toastStore";
import { approveNotes, assignNotes, remindNotes, remindProvider, reopenNotes, retryFailedNotes, retryNote, voidNotes } from "@/lib/api/notes";
import type { QueueRow } from "@/lib/api/types";
import { formatCount } from "@/lib/format";
import { QUEUE_TEXT } from "./strings";

export type ReadRow = Pick<QueueRow, "id" | "analysis_id">;

export interface QueueActions {
  approveSelected: (rows: ReadRow[]) => Promise<void>;
  approving: boolean;
  assignSelected: (noteIds: string[], userId: string | null) => Promise<boolean>;
  assigning: boolean;
  assignError: string | null;
  voidSelected: (noteIds: string[], reason: string) => Promise<void>;
  clearDialogErrors: () => void;
  remindOne: (noteId: string) => Promise<void>;
  remindingId: string | null;
  remindSelected: (noteIds: string[]) => Promise<void>;
  remindingAll: boolean;
  retryFailed: () => Promise<void>;
  retrying: boolean;
  retryOne: (noteId: string) => Promise<void>;
  retryingId: string | null;
  notice: string | null;
  error: string | null;
  signatureGate: SignatureGate;
}

export function useQueueActions(onChanged: () => void, projectId = ""): QueueActions {
  const signatureGate = useSignatureGate();
  const approve = useAction(signatureGate.gated(approveNotes));
  const assign = useAction(assignNotes);
  const remind = useAction(remindProvider);
  const remindAll = useAction(remindNotes);
  const retry = useAction(retryFailedNotes);
  const retryOneNote = useAction(retryNote);
  const reopen = useAction(reopenNotes);
  const [remindingId, setRemindingId] = useState<string | null>(null);
  const [retryingId, setRetryingId] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  async function approveSelected(rows: ReadRow[]): Promise<void> {
    const noteIds = rows.map((row) => row.id);
    const readings = Object.fromEntries(rows.flatMap((row) => (row.analysis_id ? [[row.id, row.analysis_id]] : [])));
    setNotice(null);
    remind.clearError();
    const outcome = await approve.run(noteIds, readings);
    if (!outcome.ok) return;
    const approved = outcome.value.approved;
    const text = QUEUE_TEXT.approved(formatCount(approved.length), noteIds.length - approved.length);
    showToast(text, { label: QUEUE_TEXT.undo, run: () => void undoApproval(approved) });
    onChanged();
  }

  async function undoApproval(noteIds: string[]): Promise<void> {
    const outcome = await reopen.run(noteIds);
    if (!outcome.ok) {
      showToast(outcome.error);
      return;
    }
    showToast(QUEUE_TEXT.reopened(formatCount(outcome.value.reopened.length)));
    onChanged();
  }

  async function assignSelected(noteIds: string[], userId: string | null): Promise<boolean> {
    setNotice(null);
    const outcome = await assign.run(noteIds, userId);
    if (!outcome.ok) return false;
    setNotice(QUEUE_TEXT.assignedNotice(formatCount(outcome.value.assigned.length)));
    onChanged();
    return true;
  }

  async function voidSelected(noteIds: string[], reason: string): Promise<void> {
    setNotice(null);
    const { voided } = await voidNotes(noteIds, reason);
    setNotice(QUEUE_TEXT.voidedNotice(formatCount(voided.length)));
    onChanged();
  }

  async function remindOne(noteId: string): Promise<void> {
    setNotice(null);
    approve.clearError();
    setRemindingId(noteId);
    const outcome = await remind.run(noteId);
    setRemindingId(null);
    if (outcome.ok) setNotice(QUEUE_TEXT.reminded);
  }

  async function remindSelected(noteIds: string[]): Promise<void> {
    setNotice(null);
    const outcome = await remindAll.run(noteIds);
    if (!outcome.ok) return;
    setNotice(QUEUE_TEXT.remindedMany(outcome.value.reminded.length, outcome.value.skipped.length));
    onChanged();
  }

  async function retryFailed(): Promise<void> {
    setNotice(null);
    const outcome = await retry.run(null, projectId || undefined);
    if (!outcome.ok) return;
    setNotice(QUEUE_TEXT.readingAgain(formatCount(outcome.value.queued.length)));
    onChanged();
  }

  async function retryOne(noteId: string): Promise<void> {
    setNotice(null);
    setRetryingId(noteId);
    const outcome = await retryOneNote.run(noteId);
    setRetryingId(null);
    if (!outcome.ok) return;
    setNotice(QUEUE_TEXT.readingAgain(formatCount(1)));
    onChanged();
  }

  return {
    signatureGate,
    approveSelected,
    approving: approve.pending,
    assignSelected,
    assigning: assign.pending,
    assignError: assign.error,
    voidSelected,
    clearDialogErrors: assign.clearError,
    remindOne,
    remindingId,
    remindSelected,
    remindingAll: remindAll.pending,
    retryFailed,
    retrying: retry.pending,
    retryOne,
    retryingId,
    notice,
    error: approve.error ?? remind.error ?? remindAll.error ?? retry.error ?? retryOneNote.error,
  };
}
