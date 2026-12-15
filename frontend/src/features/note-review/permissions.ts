import { canVoidNote } from "@/components/shared/noteStatus";
import type { NoteDetail, Role } from "@/lib/api/types";
import { canDo } from "@/lib/roles";
import { canManageRequest } from "./requestActivity";

export interface ReviewPermissions {
  decide: boolean;
  approve: boolean;
  ask: boolean;
  flag: boolean;
  compliance: boolean;
  retry: boolean;
  readAgain: boolean;
  reopen: boolean;
  remind: boolean;
  cancelRequest: boolean;
  askAgain: boolean;
  voidNote: boolean;
  restore: boolean;
  editVisitType: boolean;
  setPayer: boolean;
  seeRemovedComments: boolean;
  auditPackage: boolean;
}

const EDITABLE: readonly string[] = ["queued", "ready", "failed"];
const PAYER_FIXED: readonly string[] = ["exported", "voided"];

export function reviewPermissions(role: Role | null | undefined, detail: NoteDetail, userId?: string | null): ReviewPermissions {
  const { status, lane } = detail.note;
  const ready = status === "ready";
  const inCompliance = lane === "compliance";
  const sender = canDo(role, inCompliance ? "complianceDecision" : "ask");
  const open = detail.requests.find((request) => request.status === "sent");
  const manages = open !== undefined && canManageRequest(role, userId, open);
  const expired = open === undefined && detail.requests.some((request) => request.status === "expired");
  return {
    decide: ready && canDo(role, "decide"),
    approve: ready && !inCompliance && canDo(role, "approve"),
    ask: ready && sender,
    flag: ready && !inCompliance && canDo(role, "flag"),
    compliance: ready && inCompliance && canDo(role, "complianceDecision"),
    retry: status === "failed" && canDo(role, "retry"),
    readAgain: ready && readAgainReason(detail) !== null && canDo(role, "retry"),
    reopen: (status === "approved" || status === "audited") && canDo(role, "approve"),
    remind: manages,
    cancelRequest: manages,
    askAgain: expired && ready && canDo(role, "ask"),
    voidNote: canVoidNote(role, status, detail.analysis !== null),
    restore: status === "voided" && canDo(role, "restoreNote"),
    editVisitType: EDITABLE.includes(status) && canDo(role, "manageNotes"),
    setPayer: !PAYER_FIXED.includes(status) && canDo(role, "setPayer"),
    seeRemovedComments: canDo(role, "complianceDecision"),
    auditPackage: canDo(role, "complianceDecision"),
  };
}

export type ReadAgainReason = "payer" | "prompt" | "billed" | "level";

const VISIT_LEVEL_PART = "em";

export function levelUnread(detail: Pick<NoteDetail, "analysis">): boolean {
  return (detail.analysis?.failed_sections ?? []).includes(VISIT_LEVEL_PART);
}

export function readAgainReason(detail: Pick<NoteDetail, "analysis">): ReadAgainReason | null {
  if (detail.analysis?.payer_changed === true) return "payer";
  if (detail.analysis?.outdated === true) return "prompt";
  if (detail.analysis?.code_in_note === true) return "billed";
  return levelUnread(detail) ? "level" : null;
}

export function withPracticeLimits(permissions: ReviewPermissions, canAskProviders: boolean): ReviewPermissions {
  return canAskProviders ? permissions : { ...permissions, ask: false, askAgain: false };
}

export function withAuditLimits(permissions: ReviewPermissions, detail: NoteDetail): ReviewPermissions {
  if (!detail.note.project) return permissions;
  return { ...permissions, ask: false, askAgain: false };
}
