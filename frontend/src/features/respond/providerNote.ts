import type { ProviderLevelRow, ProviderRequest } from "@/lib/api/types";
import type { Mark } from "@/lib/highlight";

export type NoteRevision = ProviderRequest["texts"][number];

export type NotePlacement = "inline" | "beside";

export const DOCUMENT_SOURCE = "document";

function questionMarks(request: ProviderRequest): Mark[] {
  return request.questions.flatMap((question) => question.context.map((quote): Mark => ({ quote, tone: "warn" })));
}

function rowMarks(rows: readonly ProviderLevelRow[] | null): Mark[] {
  return (rows ?? []).flatMap((row) => row.quotes.map((quote): Mark => ({ quote, tone: row.met === false ? "warn" : "ok" })));
}

export function providerMarks(requests: readonly ProviderRequest[]): Mark[] {
  return requests.flatMap((request) => [...questionMarks(request), ...rowMarks(request.level_rows)]);
}

export function byRevision(texts: readonly NoteRevision[]): NoteRevision[] {
  return [...texts].sort((a, b) => a.revision - b.revision);
}
