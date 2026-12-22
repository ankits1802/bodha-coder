"use client";

import { useRouter } from "next/navigation";
import { showToast } from "@/components/shared/toast/toastStore";
import { urlFor } from "@/lib/api/client";
import { messageOf } from "@/lib/api/errors";
import { reopenNote } from "@/lib/api/notes";
import { getTodayCounts } from "@/lib/api/work";
import { COMPLIANCE_PATH, PROJECT_PARAM, QUEUE_PATH, notePath } from "@/lib/paths";
import { SEARCHED_PARAM } from "@/lib/queueSearch";
import { useSession } from "@/lib/session/useSession";
import { nextLaneView } from "./nextLane";
import { REVIEW_TEXT } from "./strings";
import {
  atOffset,
  forgetReviewOrder,
  leaveReviewOrder,
  nextStepAfter,
  offsetOf,
  scopeQuery,
  useNeighbours,
  type Neighbours,
  type ReviewScope,
  type Step,
} from "./useNoteData";

export interface ReviewNavigation {
  neighbours: Neighbours;
  backHref: string;
  go: (step: Step) => void;
  moveOn: (message: string) => void;
  approved: (patient: string | null, audited?: boolean) => void;
  complianceDone: (message: string) => void;
  voided: () => void;
}

export function useReviewNavigation(noteId: string, scope: ReviewScope): ReviewNavigation {
  const router = useRouter();
  const { user } = useSession();
  const neighbours = useNeighbours(noteId, scope);
  const backHref = urlFor(QUEUE_PATH, { ...scopeQuery(scope), [SEARCHED_PARAM]: null });
  const go = (step: Step) => router.push(urlFor(notePath(step.id), scopeQuery(atOffset(scope, step.offset))));

  async function nextNote(): Promise<Step | null> {
    if (neighbours.next !== null) return neighbours.next;
    if (neighbours.index !== null && neighbours.index >= neighbours.total) return null;
    return nextStepAfter(noteId, scope).catch(() => null);
  }

  async function nextLaneHref(): Promise<string> {
    if (scope.project) return urlFor(QUEUE_PATH, { [PROJECT_PARAM]: scope.project });
    const totals = await getTodayCounts().catch(() => null);
    const view = totals ? nextLaneView(totals, scope, user?.role) : null;
    return view ? urlFor(QUEUE_PATH, { lane: view.lane, reason: view.reason }) : backHref;
  }

  function goOn(next: Step | null): void {
    if (next) go(next);
    else void nextLaneHref().then((href) => router.push(href));
  }

  function undo(): void {
    reopenNote(noteId).then(
      () => {
        forgetReviewOrder(scope);
        go({ id: noteId, offset: offsetOf(scope) });
      },
      (error: unknown) => showToast(messageOf(error)),
    );
  }

  function leaveForNext(): void {
    void nextNote().then((next) => {
      leaveReviewOrder(noteId, scope);
      goOn(next);
    });
  }

  function approved(patient: string | null, audited = false): void {
    const toast = audited ? REVIEW_TEXT.auditedToast : REVIEW_TEXT.approvedToast;
    showToast(toast(patient ?? REVIEW_TEXT.patientUnknown), { label: REVIEW_TEXT.undo, run: undo });
    leaveForNext();
  }

  function moveOn(message: string): void {
    showToast(message);
    leaveForNext();
  }

  function complianceDone(message: string): void {
    leaveReviewOrder(noteId, scope);
    showToast(message);
    router.push(scope.project ? backHref : COMPLIANCE_PATH);
  }

  function voided(): void {
    leaveReviewOrder(noteId, scope);
    router.push(backHref);
  }

  return { neighbours, backHref, go, moveOn, approved, complianceDone, voided };
}
