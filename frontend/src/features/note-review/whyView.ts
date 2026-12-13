import type { Finding } from "@/lib/api/types";
import { emDetail, recordValue, stringList, textValue } from "./findings";
import { REVIEW_TEXT } from "./strings";
import { CHECKLIST_YES, CODERS_TABLES, type LevelComponent, type LevelElement, type LevelRow, type TableElement, type VisitLevel } from "./visitLevel";

export interface CountedLine {
  label: string;
  counted: boolean;
  detail: string | null;
  quotes: string[];
}

export interface ChecklistLine {
  label: string;
  mark: string;
  present: boolean;
}

export interface WhyTable {
  element: LevelElement;
  table: string | null;
  verdict: LevelComponent | null;
  level: string | null;
  rule: string | null;
  met: boolean | null;
  items: CountedLine[];
  dropped: string[];
  checklist: ChecklistLine[];
}

export interface WhyNeeds {
  billed: string | null;
  recommendation: string | null;
  gaps: string[];
  next: string[];
}

const MDM: readonly TableElement[] = ["problems", "data", "risk"];
const MIN_MET = 2;
const WORDS = REVIEW_TEXT.visitWhy;
const KIND_WORDS: Record<string, string> = {
  self_limited: "self-limited or minor",
  stable_chronic: "chronic, stable",
  acute_uncomplicated: "acute, uncomplicated",
  stable_acute: "acute, stable",
  acute_uncomplicated_inpatient: "acute, uncomplicated, at hospital inpatient or observation level of care",
  chronic_progressing: "chronic, worsening or with side effects",
  undiagnosed_uncertain: "undiagnosed, uncertain prognosis",
  acute_systemic: "acute with systemic symptoms",
  acute_complicated_injury: "acute complicated injury",
  chronic_severe: "chronic, severe exacerbation",
  threat_to_life: "threat to life or bodily function",
  multiple_morbidities_intensive: "multiple morbidities requiring intensive management",
  test_result: "result reviewed",
  test_ordered: "test ordered",
  external_note: "outside record reviewed",
  independent_historian: "independent historian",
  independent_interpretation: "independent interpretation",
  external_discussion: "discussed with an outside physician",
  prescription_drug: "prescription drug management",
  otc_drug: "over the counter",
};

function records(value: unknown): Record<string, unknown>[] {
  return Array.isArray(value) ? value.map(recordValue).filter((item): item is Record<string, unknown> => item !== null) : [];
}

function tableElement(element: LevelElement): TableElement | null {
  return MDM.find((item) => item === element) ?? null;
}

export function reasonWords(reason: string): string {
  const known: Record<string, string> = REVIEW_TEXT.level.reasons;
  return Object.hasOwn(known, reason) ? (known[reason] ?? reason) : reason.replaceAll("_", " ");
}

function lineDetail(item: Record<string, unknown>): string | null {
  const why = textValue(item.why);
  const level = textValue(item.level);
  const kind = textValue(item.kind);
  if (item.counted !== true) return why ? WORDS.notCounted(reasonWords(why)) : WORDS.uncounted;
  if (why) return level ? `${WORDS.countedAt(level)}: ${reasonWords(why)}` : reasonWords(why);
  return (kind && KIND_WORDS[kind]) ?? (level ? WORDS.countedAt(level) : null);
}

function countedLines(em: Pick<Finding, "detail">, element: LevelElement): CountedLine[] {
  return records(em.detail.evidence_items)
    .filter((item) => item.element === element)
    .map((item) => ({
      label: textValue(item.label) ?? textValue(item.kind) ?? "",
      counted: item.counted === true,
      detail: lineDetail(item),
      quotes: stringList(item.quotes),
    }));
}

function droppedLines(em: Pick<Finding, "detail">, element: LevelElement): string[] {
  return records(em.detail.unverified)
    .filter((item) => item.element === element && textValue(item.quote))
    .map((item) => REVIEW_TEXT.level.droppedItem(textValue(item.item) ?? "", textValue(item.quote) ?? ""));
}

function checklistLines(level: VisitLevel | null, table: string | null): ChecklistLine[] {
  if (!level || !table) return [];
  return level.checklist
    .filter((mark) => mark.table === table)
    .map((mark) => ({ label: mark.item, mark: mark.mark, present: mark.mark === CHECKLIST_YES }));
}

export function fallbackVerdict(row: LevelRow | undefined, rows: LevelRow[]): LevelComponent | null {
  if (!row || row.met === null) return null;
  if (row.met) return "present";
  const met = rows.filter((other) => tableElement(other.element) !== null && other.met === true).length;
  return met >= MIN_MET ? "not_required" : "absent";
}

function figure(value: string | number | null | undefined): string | null {
  if (typeof value === "number") return REVIEW_TEXT.level.minutes(value);
  return value ?? null;
}

function verdictOf(row: LevelRow | undefined, rows: LevelRow[], mdm: TableElement | null): LevelComponent | null {
  if (!mdm) return null;
  return row?.component ?? fallbackVerdict(row, rows);
}

function whyTable(em: Finding, level: VisitLevel | null, element: LevelElement): WhyTable {
  const rows = level?.rows ?? [];
  const row = rows.find((item) => item.element === element);
  const mdm = tableElement(element);
  const reading = mdm ? emDetail(em).mdm?.[mdm] : undefined;
  const table = mdm ? CODERS_TABLES[mdm] : null;
  return {
    element,
    table,
    verdict: verdictOf(row, rows, mdm),
    level: figure(row?.shown) ?? reading?.level ?? null,
    rule: reading?.reason ?? (row?.needed !== undefined && row.needed !== null ? WORDS.needs(figure(row.needed) ?? "") : null),
    met: row?.met ?? null,
    items: countedLines(em, element),
    dropped: droppedLines(em, element),
    checklist: checklistLines(level, table),
  };
}

export function whyTables(em: Finding, level: VisitLevel | null): WhyTable[] {
  const tables = MDM.map((element) => whyTable(em, level, element));
  const time = whyTable(em, level, "time");
  const hasTime = time.items.length > 0 || time.dropped.length > 0 || (time.level !== null && level?.rows.some((row) => row.element === "time"));
  return hasTime ? [...tables, time] : tables;
}

export function tablesShown(tables: WhyTable[], level: VisitLevel | null): boolean {
  return level !== null || tables.some((table) => table.level !== null || table.items.length > 0);
}

export function whySummary(reasoning: string, tables: WhyTable[]): string {
  const read = tables.filter((table) => tableElement(table.element) !== null && table.level !== null);
  if (read.length < MDM.length) return reasoning;
  const starts = MDM.map((element) => reasoning.indexOf(`${REVIEW_TEXT.level.elements[element]}: `));
  if (starts.some((at) => at < 0)) return reasoning;
  return reasoning.slice(0, Math.min(...starts)).trim() || reasoning;
}

export function whyNeeds(em: Finding, level: VisitLevel | null): WhyNeeds {
  const recommendation = level?.recommendation ?? null;
  const gaps = recommendation ? [] : (level?.gaps ?? []).map((gap) => REVIEW_TEXT.level.needsTogether(gap.needs));
  const short = level?.verdict === "upcoded" && (recommendation !== null || gaps.length > 0);
  return { billed: short ? em.code_before : null, recommendation, gaps, next: emDetail(em).nextLevelNeeds };
}
