"use client";

import { useSignatureGate } from "@/components/shared/signature/useSignatureGate";
import { useAction } from "@/hooks/useAction";
import {
  approveNote,
  askAgain,
  cancelRequest,
  changeVisitType,
  decideCompliance,
  getNoteDocument,
  remindProvider,
  reopenNote,
  retryNote,
} from "@/lib/api/notes";
import type { ComplianceDecision } from "@/lib/api/types";
import { openDocument } from "@/lib/openDocument";

interface ReviewCallbacks {
  approved: () => void;
  complianceDone: (decision: ComplianceDecision) => void;
  changed: () => void;
  voided: () => void;
}

export function useReviewActions(noteId: string, callbacks: ReviewCallbacks) {
  const signatureGate = useSignatureGate();
  const approve = useAction(signatureGate.gated((claimVersion: string | null) => approveNote(noteId, claimVersion)));
  const compliance = useAction(
    signatureGate.gated((decision: ComplianceDecision, reason: string | null, claimVersion: string | null) =>
      decideCompliance(noteId, decision, reason, claimVersion),
    ),
  );
  const retry = useAction(() => retryNote(noteId));
  const reopen = useAction(() => reopenNote(noteId));
  const cancel = useAction((requestId: string) => cancelRequest(noteId, requestId));
  const visit = useAction((visitType: string) => changeVisitType(noteId, visitType));
  const remind = useAction((requestId: string, extend: boolean) => remindProvider(noteId, extend, requestId));
  const again = useAction((requestId: string) => askAgain(noteId, requestId));
  const pdf = useAction(() => openDocument(() => getNoteDocument(noteId)));

  return {
    pending: approve.pending || compliance.pending || retry.pending || reopen.pending || visit.pending,
    error: approve.error ?? compliance.error ?? retry.error ?? reopen.error ?? visit.error ?? cancel.error ?? again.error ?? pdf.error,
    cancelPending: cancel.pending,
    remindError: remind.error,
    remindPending: remind.pending,
    askAgainPending: again.pending,
    pdfPending: pdf.pending,
    signatureGate,
    approve: async (claimVersion: string | null = null) => {
      if ((await approve.run(claimVersion)).ok) callbacks.approved();
      else callbacks.changed();
    },
    decideCompliance: async (decision: ComplianceDecision, reason: string | null, claimVersion: string | null = null) => {
      const outcome = await compliance.run(decision, reason, claimVersion);
      if (outcome.ok) callbacks.complianceDone(decision);
      else callbacks.changed();
      return outcome;
    },
    retry: async () => {
      if ((await retry.run()).ok) callbacks.changed();
    },
    reopen: async () => {
      if ((await reopen.run()).ok) callbacks.changed();
    },
    remind: async (requestId: string, extend: boolean) => {
      const outcome = await remind.run(requestId, extend);
      if (outcome.ok) callbacks.changed();
      return outcome;
    },
    askAgain: async (requestId: string) => {
      if ((await again.run(requestId)).ok) callbacks.changed();
    },
    cancelRequest: async (requestId: string) => {
      if ((await cancel.run(requestId)).ok) callbacks.changed();
    },
    changeVisitType: async (visitType: string) => {
      if ((await visit.run(visitType)).ok) callbacks.changed();
    },
    openPdf: () => void pdf.run(),
    voided: callbacks.voided,
  };
}

export type ReviewActions = ReturnType<typeof useReviewActions>;
