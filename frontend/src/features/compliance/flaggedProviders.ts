import type { ProviderMonthRow } from "@/lib/api/types";

export function flaggedProviders(rows: readonly ProviderMonthRow[]): ProviderMonthRow[] {
  return rows
    .filter((row) => row.flagged > 0)
    .sort((a, b) => b.flagged - a.flagged || b.notes - a.notes || a.provider_name.localeCompare(b.provider_name));
}
