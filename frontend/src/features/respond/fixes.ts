import { fixRuns, type FixRun } from "@/components/shared/fixListing";
import { inFixOrder } from "@/components/shared/fixOrder";
import type { ProviderFix } from "@/lib/api/types";
import { RESPOND_TEXT } from "./strings";

const WORDS = RESPOND_TEXT.fixes;

export function fixText(fix: ProviderFix): string {
  if (fix.text) return fix.text;
  if (fix.element) return WORDS.elements[fix.element];
  return fix.kind === "visit_level" ? WORDS.levelSupport : WORDS.unworded;
}

export function fixKind(fix: ProviderFix): string {
  return WORDS.kinds[fix.kind];
}

export function orderedFixes(fixes: readonly ProviderFix[]): ProviderFix[] {
  return inFixOrder(fixes, (fix) => fix.section);
}

export function fixLines(fixes: readonly ProviderFix[]): FixRun<ProviderFix>[] {
  return fixRuns(orderedFixes(fixes), (fix) => fix.listing);
}
