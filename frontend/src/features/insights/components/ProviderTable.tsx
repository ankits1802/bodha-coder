import { Table, Td, Th, Tr } from "@/components/ui/Table";
import type { ProviderMonthRow } from "@/lib/api/types";
import { formatCount } from "@/lib/format";
import { INSIGHTS_TEXT } from "../strings";

type CountKey = Exclude<keyof ProviderMonthRow, "provider_id" | "provider_name">;

const COUNT_COLUMNS: readonly CountKey[] = [
  "notes",
  "matched",
  "billed_too_high",
  "billed_too_low",
  "accepted_lower",
  "added_addendum",
  "approved_higher",
  "kept_billed",
  "asked",
  "flagged",
  "high_risk",
  "straight_to_billing",
  "copied_text",
];

const NAME_CELL = "sticky left-0 z-1 bg-surface";

export function ProviderTable({ providers, month }: { providers: ProviderMonthRow[]; month: string }) {
  const words = INSIGHTS_TEXT.columns;
  return (
    <Table label={INSIGHTS_TEXT.providersLabel(month)} minWidth="xl" pinned="start">
      <thead>
        <tr>
          <Th className={NAME_CELL} data-pinned="start">
            {words.provider}
          </Th>
          {COUNT_COLUMNS.map((key) => (
            <Th key={key} className="text-right">
              {words[key]}
            </Th>
          ))}
        </tr>
      </thead>
      <tbody>
        {providers.map((provider) => (
          <Tr key={provider.provider_id} className="group">
            <Td className={`${NAME_CELL} font-medium group-hover:bg-row-hover`} data-pinned="start">
              {provider.provider_name}
            </Td>
            {COUNT_COLUMNS.map((key) => (
              <Td key={key} className="text-right tabular-nums">
                {formatCount(provider[key])}
              </Td>
            ))}
          </Tr>
        ))}
      </tbody>
    </Table>
  );
}
