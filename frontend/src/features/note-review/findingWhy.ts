import type { Finding } from "@/lib/api/types";
import { stringList, textValue } from "./findings";

export interface WhyRule {
  id: string;
  title: string;
  source: string;
  section: string;
  url: string | null;
}

export interface WhyAlternative {
  code: string;
  why: string;
}

export interface FindingWhy {
  rules: WhyRule[];
  quotes: string[];
  alternatives: WhyAlternative[];
  wouldChange: string[];
}

const SAFE_LINK = "https://";

function entries(value: unknown): Record<string, unknown>[] {
  if (!Array.isArray(value)) return [];
  return value.filter((item): item is Record<string, unknown> => Boolean(item) && typeof item === "object");
}

function rule(item: Record<string, unknown>): WhyRule | null {
  const id = textValue(item.id);
  const title = textValue(item.title);
  if (!id || !title) return null;
  const url = textValue(item.url);
  return { id, title, source: textValue(item.source) ?? "", section: textValue(item.section) ?? "", url: url && url.startsWith(SAFE_LINK) ? url : null };
}

function alternative(item: Record<string, unknown>): WhyAlternative | null {
  const code = textValue(item.code);
  return code ? { code, why: textValue(item.why) ?? "" } : null;
}

export function findingWhy(finding: Pick<Finding, "detail">): FindingWhy | null {
  const why = finding.detail.why;
  if (!why || typeof why !== "object" || Array.isArray(why)) return null;
  const parts = why as Record<string, unknown>;
  const result = {
    rules: entries(parts.rules).map(rule).filter((item): item is WhyRule => item !== null),
    quotes: stringList(parts.quotes),
    alternatives: entries(parts.alternatives).map(alternative).filter((item): item is WhyAlternative => item !== null),
    wouldChange: stringList(parts.would_change),
  };
  const empty = result.rules.length + result.quotes.length + result.alternatives.length + result.wouldChange.length === 0;
  return empty ? null : result;
}
