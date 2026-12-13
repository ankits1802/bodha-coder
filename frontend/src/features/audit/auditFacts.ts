import { LEVEL_GROUP_TONES } from "@/components/shared/levelGroups";
import type { StatusTone } from "@/components/ui/StatusDot";
import { urlFor } from "@/lib/api/client";
import type { AuditFigures, AuditNote, AuditProject, AuditState, NoteOutcome, PatientSeenOften } from "@/lib/api/types";
import { formatCalendarDay, formatMoney, formatPercent, ratio } from "@/lib/format";
import { PROJECT_PARAM, notePath } from "@/lib/paths";
import { AUDIT_TEXT } from "./strings";

const MINUTES_PER_HOUR = 60;
const words = AUDIT_TEXT.project;

export const STATE_TONES: Record<AuditState, StatusTone> = { empty: "neutral", reading: "low", incomplete: "warn", ready: "ok", closed: "neutral" };

export function projectDates(project: Pick<AuditProject, "starts_on" | "ends_on">): string {
  return AUDIT_TEXT.dates(formatCalendarDay(project.starts_on, "year"), formatCalendarDay(project.ends_on, "year"));
}

export function projectCodes(project: Pick<AuditProject, "billed_codes">): string {
  return project.billed_codes?.join(", ") ?? words.everyVisit;
}

export function timeLeft(minutes: number | null): string | null {
  if (minutes === null || minutes <= 0) return null;
  if (minutes < MINUTES_PER_HOUR) return words.minutesLeft(minutes);
  return words.hoursLeft(Math.round(minutes / MINUTES_PER_HOUR));
}

export function levelCorrectShare(figures: AuditFigures): number | null {
  return ratio(figures.level_correct, figures.level_correct + figures.billed_higher + figures.billed_lower);
}

export function shareOfRead(count: number, figures: AuditFigures): string {
  return words.ofRead(formatPercent(ratio(count, figures.read)));
}

export function agreement(figures: AuditFigures): { value: string; note: string } {
  if (figures.compared === 0) return { value: formatPercent(null), note: words.noCoder };
  return { value: formatPercent(ratio(figures.agreed, figures.compared)), note: words.compared(figures.compared) };
}

export function revertNote(figures: AuditFigures): string {
  return figures.unpriced > 0 ? words.unpriced(figures.unpriced) : words.medicare;
}

export function patientCount(patients: readonly Pick<PatientSeenOften, "provider_id" | "patient_name">[]): number {
  const keys = patients.map((patient) => `${patient.provider_id}:${patient.patient_name.toLowerCase().split(/[^a-z]+/).filter(Boolean).sort().join(" ")}`);
  return new Set(keys).size;
}

export function toRevert(difference: number | null): string {
  return difference !== null && difference < 0 ? formatMoney(-difference) : formatMoney(null);
}

const OUTCOME_TONES: Record<NoteOutcome, StatusTone> = { ...LEVEL_GROUP_TONES, missing_modifier: "warn" };
const READ_STATUSES: readonly AuditNote["status"][] = ["ready", "approved", "exported", "audited"];

export function outcomeView(note: Pick<AuditNote, "status" | "outcome">): { tone: StatusTone; label: string } {
  const words = AUDIT_TEXT.notes;
  if (note.outcome) return { tone: OUTCOME_TONES[note.outcome], label: words.statuses[note.outcome] };
  return { tone: "neutral", label: READ_STATUSES.includes(note.status) ? words.unlevelled : words.notRead };
}

export function auditNoteHref(noteId: string, projectId: string): string {
  return urlFor(notePath(noteId), { [PROJECT_PARAM]: projectId });
}
