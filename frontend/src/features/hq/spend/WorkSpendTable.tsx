import { Panel } from "@/components/ui/Panel";
import { Table, Td, Th, Tr } from "@/components/ui/Table";
import type { WorkSpend } from "@/lib/api/types";
import { formatCount, formatMoney, formatUnitCost } from "@/lib/format";
import { HQ_TEXT } from "../strings";

const words = HQ_TEXT.spend.work;
const NUMBER_CELL = "text-right whitespace-nowrap tabular-nums";

export function WorkSpendTable({ work }: { work: WorkSpend[] }) {
  if (work.length === 0) return null;
  return (
    <Panel aria-label={words.label}>
      <Table label={words.label} minWidth="md">
        <thead>
          <tr>
            <Th>{words.work}</Th>
            <Th className="text-right">{words.reads}</Th>
            <Th className="text-right">{words.notes}</Th>
            <Th className="text-right">{words.cost}</Th>
            <Th className="text-right">{words.costPerNote}</Th>
          </tr>
        </thead>
        <tbody>
          {work.map((row) => (
            <Tr key={row.project_id ?? "regular"}>
              <Td className="whitespace-nowrap font-medium">{row.project_name ?? words.regular}</Td>
              <Td className={NUMBER_CELL}>{formatCount(row.analyses)}</Td>
              <Td className={NUMBER_CELL}>{formatCount(row.notes)}</Td>
              <Td className={`${NUMBER_CELL} font-medium`}>{formatMoney(row.cost_usd)}</Td>
              <Td className={NUMBER_CELL}>{formatUnitCost(row.cost_per_note_usd)}</Td>
            </Tr>
          ))}
        </tbody>
      </Table>
    </Panel>
  );
}
