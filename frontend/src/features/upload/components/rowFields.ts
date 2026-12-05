import type { EntryField } from "../uploadEntries";

export function fieldId(entryId: string, field: EntryField): string {
  return `${entryId}-${field}`;
}
