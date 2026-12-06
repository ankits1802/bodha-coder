import type { AddendumRequestView, Role } from "@/lib/api/types";
import { formatDateTime } from "@/lib/format";
import { canDo } from "@/lib/roles";
import { REVIEW_TEXT } from "./strings";

const COMPLIANCE_ROLE: Role = "compliance";

export function requestActivity(request: AddendumRequestView): string[] {
  const words = REVIEW_TEXT.questions;
  if (request.status === "cancelled") {
    return request.cancelled_at ? [words.cancelledOn(formatDateTime(request.cancelled_at))] : [];
  }
  if (request.status !== "sent") return [];
  const facts: string[] = [];
  if (request.scheduled_at) facts.push(words.scheduled(formatDateTime(request.scheduled_at)));
  if (request.emailed_at) facts.push(words.emailed(formatDateTime(request.emailed_at)));
  if (request.reminders > 0 && request.last_reminded_at) {
    facts.push(words.reminders(request.reminders, formatDateTime(request.last_reminded_at)));
  }
  if (request.verified_at) facts.push(words.verified);
  else if (request.opened_at) facts.push(words.opened);
  else if (request.emailed_at) facts.push(words.notOpened);
  facts.push(request.extended ? words.dueExtended(formatDateTime(request.expires_at)) : words.due(formatDateTime(request.expires_at)));
  return facts;
}

export function remindWaits(request: AddendumRequestView, now: Date): boolean {
  return request.remind_after !== null && new Date(request.remind_after).getTime() > now.getTime();
}

export function canManageRequest(role: Role | null | undefined, userId: string | null | undefined, request: AddendumRequestView): boolean {
  if (canDo(role, "ask")) return true;
  return role === COMPLIANCE_ROLE && userId !== null && userId !== undefined && request.asked_by === userId;
}
