import type { StatusTone } from "@/components/ui/StatusDot";
import type { Finding } from "@/lib/api/types";
import { recordValue, stringList, textValue } from "./findings";

export type VisitVerdict = "upcoded" | "downcoded" | "supported" | "unconfirmed";
export type LevelElement = "problems" | "data" | "risk" | "time";
export type RaiseBlock = "critical_audit_risk" | "time_only" | "capped";
export type LevelRail = "mdm" | "time" | "code_review";
export type LevelComponent = "present" | "absent" | "not_required";

export interface LevelRow {
  element: LevelElement;
  needed: string | number | null;
  shown: string | number | null;
  met: boolean | null;
  component: LevelComponent | null;
  quotes: string[];
}

export interface ChecklistMark {
  table: string;
  item: string;
  mark: string;
}

export interface LevelGap {
  elements: string[];
  needs: string[];
}

export interface NotCounted {
  label: string;
  reason: string;
}

export interface DroppedQuote {
  item: string;
  quote: string;
}

export interface VisitLevel {
  verdict: VisitVerdict | null;
  rows: LevelRow[];
  gaps: LevelGap[];
  notCounted: NotCounted[];
  dropped: DroppedQuote[];
  blocked: { code: string; reason: RaiseBlock } | null;
  rail: { code: string; kind: LevelRail } | null;
  recommendation: string | null;
  checklist: ChecklistMark[];
}

export const VERDICT_TONES: Record<VisitVerdict, StatusTone> = {
  upcoded: "bad",
  downcoded: "warn",
  supported: "ok",
  unconfirmed: "neutral",
};

const VERDICTS: readonly VisitVerdict[] = ["upcoded", "downcoded", "supported", "unconfirmed"];
const ELEMENTS: readonly LevelElement[] = ["problems", "data", "risk", "time"];
const BLOCKS: readonly RaiseBlock[] = ["critical_audit_risk", "time_only"];
const RAILS: readonly LevelRail[] = ["mdm", "time", "code_review"];
const COMPONENTS: readonly LevelComponent[] = ["present", "absent", "not_required"];
const BECAUSE = " because ";

function records(value: unknown): Record<string, unknown>[] {
  return Array.isArray(value) ? value.map(recordValue).filter((item): item is Record<string, unknown> => item !== null) : [];
}

function figure(value: unknown): string | number | null {
  if (typeof value === "number" && Number.isFinite(value)) return value;
  return textValue(value);
}

function levelRow(row: Record<string, unknown>): LevelRow | null {
  const element = ELEMENTS.find((item) => item === row.element);
  if (!element) return null;
  const met = typeof row.met === "boolean" ? row.met : null;
  const component = COMPONENTS.find((item) => item === row.component) ?? null;
  return { element, needed: figure(row.needed), shown: figure(row.shown), met, component, quotes: stringList(row.quotes) };
}

function checklistMark(item: Record<string, unknown>): ChecklistMark | null {
  const table = textValue(item.table);
  const label = textValue(item.item);
  const mark = textValue(item.mark);
  return table && label && mark ? { table, item: label, mark } : null;
}

function notCounted(item: Record<string, unknown>): NotCounted | null {
  const reason = textValue(item.why);
  const label = textValue(item.label) ?? textValue(item.kind);
  return reason && label ? { label, reason } : null;
}

function dropped(item: Record<string, unknown>): DroppedQuote | null {
  const quote = textValue(item.quote);
  return quote ? { item: textValue(item.item) ?? "", quote } : null;
}

function blocked(detail: Record<string, unknown>): VisitLevel["blocked"] {
  const code = textValue(detail.raise_target);
  if (!code) return null;
  const reason = BLOCKS.find((item) => item === detail.raise_blocked);
  if (reason) return { code, reason };
  return detail.raise_capped === true ? { code, reason: "capped" } : null;
}

function rail(detail: Record<string, unknown>): VisitLevel["rail"] {
  const code = textValue(detail.model_code);
  const kind = RAILS.find((item) => item === detail.rail);
  return code && kind ? { code, kind } : null;
}

export function visitLevel(finding: Pick<Finding, "kind" | "detail">): VisitLevel | null {
  if (finding.kind !== "em") return null;
  const detail = finding.detail;
  const rows = records(detail.levels).map(levelRow).filter((row): row is LevelRow => row !== null);
  if (rows.length === 0) return null;
  return {
    verdict: VERDICTS.find((item) => item === detail.verdict) ?? null,
    rows,
    gaps: records(detail.gaps).map((gap) => ({ elements: stringList(gap.elements), needs: stringList(gap.needs) })).filter((gap) => gap.needs.length > 0),
    notCounted: records(detail.evidence_items).map(notCounted).filter((item): item is NotCounted => item !== null),
    dropped: records(detail.unverified).map(dropped).filter((item): item is DroppedQuote => item !== null),
    blocked: blocked(detail),
    rail: rail(detail),
    recommendation: textValue(detail.recommendation),
    checklist: records(detail.checklist).map(checklistMark).filter((item): item is ChecklistMark => item !== null),
  };
}

export function supportedBecause(reasoning: string): string {
  const at = reasoning.indexOf(BECAUSE);
  return at >= 0 ? reasoning.slice(at + BECAUSE.length) : reasoning;
}
