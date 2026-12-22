import type { StatusTone } from "@/components/ui/StatusDot";
import { sentence } from "@/lib/api/errors";
import type { IntakeMessage } from "@/lib/api/types";
import { EMAIL_INTAKE_TEXT } from "./strings";

const words = EMAIL_INTAKE_TEXT;

function heldFiles(message: IntakeMessage): number {
  return message.files.filter((file) => file.outcome === "held").length;
}

function receivedFiles(message: IntakeMessage): string {
  const held = heldFiles(message);
  const parts = [
    message.accepted_files > 0 ? words.accepted(message.accepted_files) : null,
    held > 0 ? words.held(held) : null,
    message.refused_files > 0 ? words.alsoRefused(message.refused_files).toLowerCase() : null,
  ];
  return parts.filter((part) => part !== null).join(", ");
}

export function messageSummary(message: IntakeMessage): string {
  if (message.outcome === "test") return words.testMessage;
  if (message.outcome === "accepted" || message.outcome === "held") return receivedFiles(message);
  return message.reason ? words.reasons[message.reason] : words.reasons.files_refused;
}

export function messageTone(message: IntakeMessage): StatusTone {
  if (message.outcome === "refused") return "bad";
  return message.refused_files > 0 || message.outcome === "held" ? "warn" : "ok";
}

export function refusedReasons(message: IntakeMessage): string[] {
  const reasons = message.files.flatMap((file) => (file.outcome === "refused" && file.reason ? [sentence(file.reason)] : []));
  return [...new Set(reasons)];
}
