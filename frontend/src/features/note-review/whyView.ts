import type { Finding } from "@/lib/api/types";
import { emDetail, recordValue, stringList, textValue } from "./findings";
import { REVIEW_TEXT } from "./strings";
import type { LevelElement, LevelRow, VisitLevel } from "./visitLevel";

export type TableVerdict = "present" | "absent" | "not_required";

export interface CountedLine {
  label: string;
  counted: boolean;
  detail: string | null;
  quotes: string[];
}

export interface ChecklistLine {
  label: string;
  present: boolean;
}

export interface WhyTable {
  element: LevelElement;
  verdict: TableVerdict | null;
  level: string | null;
  rule: string | null;
  met: boolean | null;
  items: CountedLine[];
  dropped: string[];
  checklist: ChecklistLine[];
}

export interface NeedsGroup {
  element: LevelElement | null;
  qualify: number | null;
  lines: string[];
}

const MDM: readonly LevelElement[] = ["problems", "data", "risk"];
const VERDICTS: readonly TableVerdict[] = ["present", "absent", "not_required"];
const MIN_MET = 2;
const WORDS = REVIEW_TEXT.visitWhy;
const KIND_WORDS: Record<string, string> = {
  self_limited: "self-limited or minor",
  stable_chronic: "chronic, stable",
  acute_uncomplicated: "acute, uncomplicated",
  stable_acute: "acute, stable",
  chronic_progressing: "chronic, worsening or with side effects",
  undiagnosed_uncertain: "undiagnosed, uncertain prognosis",
  acute_systemic: "acute with systemic symptoms",
  acute_complicated_injury: "acute complicated injury",
  chronic_severe: "chronic, severe exacerbation",
  threat_to_life: "threat to life or bodily function",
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

function engineTable(em: Pick<Finding, "detail">, element: LevelElement): Record<string, unknown> | null {
  return records(em.detail.tables).find((table) => table.element === element) ?? null;
}

function checklist(table: Record<string, unknown> | null): ChecklistLine[] {
  return records(table?.checklist)
    .map((line) => ({ label: textValue(line.label) ?? "", present: line.present === true }))
    .filter((line) => line.label !== "");
}

export function fallbackVerdict(row: LevelRow | undefined, rows: LevelRow[]): TableVerdict | null {
  if (!row || row.met === null) return null;
  if (row.met) return "present";
  const met = rows.filter((other) => MDM.includes(other.element) && other.met === true).length;
  return met >= MIN_MET ? "not_required" : "absent";
}

function figure(value: string | number | null | undefined): string | null {
  if (typeof value === "number") return REVIEW_TEXT.level.minutes(value);
  return value ?? null;
}

function whyTable(em: Finding, level: VisitLevel | null, element: LevelElement): WhyTable {
  const rows = level?.rows ?? [];
  const row = rows.find((item) => item.element === element);
  const engine = engineTable(em, element);
  const mdm = element === "time" ? null : emDetail(em).mdm?.[element];
  return {
    element,
    verdict: VERDICTS.find((verdict) => verdict === engine?.verdict) ?? (element === "time" ? null : fallbackVerdict(row, rows)),
    level: textValue(engine?.level) ?? figure(row?.shown) ?? mdm?.level ?? null,
    rule: mdm?.reason ?? (row?.needed !== undefined && row.needed !== null ? WORDS.needs(figure(row.needed) ?? "") : null),
    met: row?.met ?? null,
    items: countedLines(em, element),
    dropped: droppedLines(em, element),
    checklist: checklist(engine),
  };
}

export function whyTables(em: Finding, level: VisitLevel | null): WhyTable[] {
  const tables = MDM.map((element) => whyTable(em, level, element));
  const time = whyTable(em, level, "time");
  const hasTime = time.items.length > 0 || time.dropped.length > 0 || (time.level !== null && level?.rows.some((row) => row.element === "time"));
  return hasTime ? [...tables, time] : tables;
}

export function needsGroups(em: Finding, level: VisitLevel | null): NeedsGroup[] {
  const engine = records(em.detail.tables)
    .map((table) => ({ table, needs: recordValue(table.needs) }))
    .filter(({ needs }) => needs !== null && stringList(needs.lines).length > 0)
    .map(({ table, needs }) => ({
      element: MDM.find((element) => element === table.element) ?? null,
      qualify: typeof needs?.qualify === "number" ? needs.qualify : null,
      lines: stringList(needs?.lines),
    }));
  if (engine.length > 0) return engine;
  const gaps = (level?.gaps ?? []).map((gap) => REVIEW_TEXT.level.needsTogether(gap.needs));
  return gaps.length > 0 ? [{ element: null, qualify: 1, lines: gaps }] : [];
}

export function nextLevelLines(em: Finding): string[] {
  return emDetail(em).nextLevelNeeds;
}
