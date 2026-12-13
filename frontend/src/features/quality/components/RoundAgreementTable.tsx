import { formatRate } from "@/components/shared/rates";
import { LEVEL_GROUP_TONES } from "@/components/shared/levelGroups";
import { StatusDot } from "@/components/ui/StatusDot";
import { Table, Td, Th, Tr } from "@/components/ui/Table";
import type { GroupAgreement } from "@/lib/api/types";
import { formatCount } from "@/lib/format";
import { LEVEL_GROUP_LABELS } from "@/lib/labels";
import { QUALITY_TEXT } from "../strings";

const COUNTS = ["rounds", "checked", "right", "not_right"] as const;

export function RoundAgreementTable({ groups }: { groups: GroupAgreement[] }) {
  const words = QUALITY_TEXT.rounds.columns;
  return (
    <Table label={QUALITY_TEXT.rounds.label} minWidth="md">
      <thead>
        <tr>
          <Th>{words.group}</Th>
          {COUNTS.map((key) => (
            <Th key={key} className="text-right">
              {words[key]}
            </Th>
          ))}
          <Th>{words.agreement}</Th>
        </tr>
      </thead>
      <tbody>
        {groups.map((row) => (
          <Tr key={row.level_group}>
            <Td className="font-medium">
              <StatusDot size="cell" tone={LEVEL_GROUP_TONES[row.level_group]}>{LEVEL_GROUP_LABELS[row.level_group]}</StatusDot>
            </Td>
            {COUNTS.map((key) => (
              <Td key={key} className="text-right tabular-nums">
                {formatCount(row[key])}
              </Td>
            ))}
            <Td className="tabular-nums">{formatRate(row.agreement)}</Td>
          </Tr>
        ))}
      </tbody>
    </Table>
  );
}
