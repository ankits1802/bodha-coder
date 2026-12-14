import type { BilledSource } from "@/lib/api/types";
import { REVIEW_TEXT } from "./strings";

const MISSING: BilledSource = "none";

export function sourceCaption(source: BilledSource | null | undefined): string | null {
  return source === "upload" || source === "note" ? REVIEW_TEXT.billedSource[source] : null;
}

export function lacksBilledCode(source: BilledSource | null | undefined): boolean {
  return source === MISSING;
}
