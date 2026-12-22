import { listedWords } from "@/components/shared/fixListing";
import type { Finding, FixItem, NoteDetail } from "@/lib/api/types";
import { requiredLines } from "./auditView";
import { textValue } from "./findings";
import { fixSource } from "./fixChoices";
import { REVIEW_TEXT } from "./strings";

export interface FixWords {
  title: string;
  why: string | null;
}

type WordsSource = Pick<NoteDetail, "analysis" | "findings">;

const REQUIRED_PREFIX = "required:";
const VISIT_KEY = "necessity";

export function quoted(quote: string): string {
  return `“${quote}”`;
}

export function fixFinding(item: Pick<FixItem, "finding_key">, detail: Pick<NoteDetail, "findings">): Finding | null {
  return detail.findings.find((finding) => finding.key === item.finding_key) ?? null;
}

function requiredWords(element: string, detail: WordsSource): FixWords {
  const line = requiredLines(detail.analysis?.audit).find((candidate) => candidate.label === element);
  return { title: element, why: line?.note ?? null };
}

function gapWords(item: FixItem, finding: Finding | null): FixWords {
  const quote = item.listing?.label ?? null;
  if (!finding) return { title: listedWords(item, item.text), why: null };
  return { title: finding.title, why: quote ? quoted(quote) : textValue(finding.reasoning) };
}

export function fixWords(item: FixItem, detail: WordsSource): FixWords {
  if (item.key.startsWith(REQUIRED_PREFIX)) return requiredWords(item.key.slice(REQUIRED_PREFIX.length), detail);
  if (item.key === VISIT_KEY) return { title: REVIEW_TEXT.fix.visitReason, why: item.detail ?? null };
  const finding = fixFinding(item, detail);
  const source = fixSource(item);
  if (source === "specificity") return gapWords(item, finding);
  if (source === "meat" && finding) return { title: finding.title, why: textValue(finding.detail.meat) ?? textValue(finding.reasoning) };
  return { title: listedWords(item, item.text), why: item.detail ?? textValue(finding?.reasoning) };
}
