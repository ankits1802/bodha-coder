import type { StatusTone } from "@/components/ui/StatusDot";
import type { ClaimChecks, ClaimEdit, PayerFlag, PayerFlagSeverity } from "@/lib/api/types";
import { formatCalendarDay } from "@/lib/format";
import { CLAIM_CHECK_TEXT } from "./strings";

export interface ClaimCheckItem {
  key: string;
  tone: StatusTone;
  status: string;
  codes: string[];
  detail: string | null;
}

const WORDS = CLAIM_CHECK_TEXT;

const SEVERITY_TONES: Record<PayerFlagSeverity, StatusTone> = { denial: "bad", risk: "warn", reminder: "neutral" };

function editItem(edit: ClaimEdit, index: number): ClaimCheckItem {
  const key = `${edit.kind}:${index}`;
  if (edit.kind === "mue") {
    return { key, tone: "bad", status: WORDS.overLimit(edit.limit), codes: [WORDS.units(edit.code, edit.units)], detail: null };
  }
  if (edit.kind === "aoc") {
    return { key, tone: "bad", status: WORDS.noPrimary, codes: [edit.code], detail: null };
  }
  const codes = [edit.column1, edit.column2];
  if (edit.bypassed_by) return { key, tone: "ok", status: WORDS.bypassed(edit.bypassed_by), codes, detail: null };
  return { key, tone: "bad", status: WORDS.together, codes, detail: edit.modifier_allowed ? WORDS.modifierAllowed : null };
}

function flagDetail(flag: PayerFlag): string | null {
  const parts = [
    flag.earlier ? WORDS.earlierInitial(formatCalendarDay(flag.earlier, "year")) : null,
    flag.suggested ? WORDS.suggested(flag.suggested) : null,
    flag.others && flag.others.length > 0 ? WORDS.others(flag.others.join(", ")) : null,
  ].filter((part): part is string => part !== null);
  return parts.length > 0 ? parts.join(" · ") : null;
}

function flagItem(flag: PayerFlag, index: number): ClaimCheckItem {
  return {
    key: `${flag.rule}:${index}`,
    tone: SEVERITY_TONES[flag.severity],
    status: WORDS.rules[flag.rule],
    codes: flag.codes,
    detail: flagDetail(flag),
  };
}

function notice(key: string, tone: StatusTone, status: string): ClaimCheckItem {
  return { key, tone, status, codes: [], detail: null };
}

const FLAGGED: readonly StatusTone[] = ["bad", "warn"];

export function claimCheckSummary(checks: ClaimChecks): string {
  const items = claimCheckItems(checks);
  const flagged = items.filter((item) => FLAGGED.includes(item.tone));
  if (flagged.length > 1) return WORDS.flagged(flagged.length);
  return (flagged[0] ?? items[0])?.status ?? WORDS.clean;
}

export function claimCheckItems(checks: ClaimChecks): ClaimCheckItem[] {
  const items = [...checks.edits.map(editItem), ...checks.payer_flags.map(flagItem)];
  const notices: ClaimCheckItem[] = [];
  if (!checks.ncci.covers) notices.push(notice("ncci", "neutral", WORDS.notLoaded(checks.ncci.quarter)));
  if (checks.payer === null) notices.push(notice("payer", "neutral", WORDS.payerNotSet));
  if (items.length === 0 && checks.ncci.covers) notices.unshift(notice("clean", "ok", WORDS.clean));
  return [...items, ...notices];
}
