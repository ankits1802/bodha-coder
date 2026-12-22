import type { StatusTone } from "@/components/ui/StatusDot";
import type { EhrDocument, EhrPullRun } from "@/lib/api/types";
import { formatMegabytes } from "@/lib/format";
import { EHR_TEXT } from "./strings";

const words = EHR_TEXT;

export function runTone(run: EhrPullRun): StatusTone {
  if (run.outcome === "failed" || run.outcome === "interrupted") return "bad";
  if (run.outcome === "running" || run.outcome === "partial") return "neutral";
  return run.refused > 0 ? "warn" : "ok";
}

export function runSummary(run: EhrPullRun): string {
  const outcome = words.outcomes[run.outcome];
  if (run.reason) return `${outcome}: ${words.runReasons[run.reason]}`;
  if (run.stopped_by && run.stop_limit !== null) return `${outcome}: ${words.stops[run.stopped_by](run.stop_limit)}`;
  return outcome;
}

export function documentTone(document: EhrDocument): StatusTone {
  if (document.outcome === "refused") return "bad";
  if (document.outcome === "held") return "warn";
  return document.outcome === "duplicate" ? "neutral" : "ok";
}

function reasonText(document: EhrDocument, maxFileMb: number): string | null {
  if (document.reason !== "too_large") return document.reason ? words.documentReasons[document.reason] : null;
  return document.file_bytes === null ? words.tooLargeUnknown(maxFileMb) : words.tooLarge(formatMegabytes(document.file_bytes), maxFileMb);
}

export function documentSummary(document: EhrDocument, maxFileMb: number): string {
  const outcome = words.documentOutcomes[document.outcome];
  const reason = reasonText(document, maxFileMb);
  return reason ? `${outcome}: ${reason}` : outcome;
}
