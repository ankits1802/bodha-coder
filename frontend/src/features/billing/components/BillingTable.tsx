"use client";

import Link from "next/link";
import { CodeList } from "@/components/shared/CodeList";
import { Panel } from "@/components/ui/Panel";
import { StatusDot } from "@/components/ui/StatusDot";
import { GroupRow, Table, Td, Th, Tr } from "@/components/ui/Table";
import { usePracticeToday } from "@/hooks/usePracticeToday";
import type { BillingRow } from "@/lib/api/types";
import { formatCalendarDay, formatCount, formatMoney } from "@/lib/format";
import { notePath } from "@/lib/paths";
import { useSession } from "@/lib/session/useSession";
import { groupByServiceDate, momentLabel, type PracticeClock } from "../billingRows";
import { BILLING_TEXT, CLAIM_TEXT } from "../strings";
import { DefensePacketButton } from "@/components/shared/defense/DefensePacketButton";
import { ClaimCell } from "./ClaimCell";

function ReviewCell({ changed, held }: { changed: number; held: boolean }) {
  if (held) return <StatusDot size="cell" tone="warn">{BILLING_TEXT.heldForConfirmation}</StatusDot>;
  if (changed > 0) return <StatusDot size="cell" tone="low">{BILLING_TEXT.changed(formatCount(changed))}</StatusDot>;
  return <StatusDot size="cell" tone="ok">{BILLING_TEXT.asBilled}</StatusDot>;
}

function ApprovedCell({ row, clock }: { row: BillingRow; clock: PracticeClock }) {
  const when = row.approved_at ? momentLabel(row.approved_at, clock) : null;
  return (
    <span className="flex flex-col whitespace-nowrap text-secondary">
      <span>{when ? BILLING_TEXT.approvedAt(row.approved_by, when) : row.approved_by}</span>
      {row.exported_at ? (
        <span className="text-footnote text-tertiary">{BILLING_TEXT.exportedAt(momentLabel(row.exported_at, clock))}</span>
      ) : null}
    </span>
  );
}

interface ClaimColumnProps {
  showClaims: boolean;
  onDetails: (row: BillingRow) => void;
}

function BillingRowView({ row, clock, showClaims, onDetails }: { row: BillingRow; clock: PracticeClock } & ClaimColumnProps) {
  return (
    <Tr>
      <Td part="title" className="whitespace-nowrap">
        <Link href={notePath(row.id)} className="font-medium hover:underline">
          {row.patient_name ?? row.id}
        </Link>
      </Td>
      <Td className="whitespace-nowrap text-secondary">{row.provider_name}</Td>
      <Td>
        <CodeList codes={row.codes} />
      </Td>
      <Td label={BILLING_TEXT.columns.estimate} className="text-right text-secondary tabular-nums">{formatMoney(row.estimate)}</Td>
      <Td>
        <ReviewCell changed={row.changed} held={row.held} />
      </Td>
      {showClaims ? (
        <Td>
          <ClaimCell row={row} onDetails={onDetails} />
        </Td>
      ) : null}
      <Td>
        <ApprovedCell row={row} clock={clock} />
      </Td>
      <Td>
        <DefensePacketButton noteId={row.id} size="sm" />
      </Td>
    </Tr>
  );
}

export function BillingTable({ rows, showClaims, onDetails }: { rows: BillingRow[] } & ClaimColumnProps) {
  const { user } = useSession();
  const clock = { today: usePracticeToday(), timeZone: user?.practice?.time_zone };
  const words = BILLING_TEXT.columns;
  return (
    <Panel as="div">
      <Table label={BILLING_TEXT.tableLabel} minWidth={showClaims ? "xl" : "lg"} stacked>
        <thead>
          <tr>
            <Th>{words.patient}</Th>
            <Th>{words.provider}</Th>
            <Th>{words.codes}</Th>
            <Th wrap className="text-right">{words.estimate}</Th>
            <Th>{words.review}</Th>
            {showClaims ? <Th>{CLAIM_TEXT.column}</Th> : null}
            <Th>{words.approvedBy}</Th>
            <Th>{words.packet}</Th>
          </tr>
        </thead>
        {groupByServiceDate(rows).map((group) => (
          <tbody key={group.day}>
            <GroupRow colSpan={showClaims ? 8 : 7}>
              {BILLING_TEXT.seenGroup(formatCalendarDay(group.day), formatCount(group.rows.length))}
            </GroupRow>
            {group.rows.map((row) => (
              <BillingRowView key={row.id} row={row} clock={clock} showClaims={showClaims} onDetails={onDetails} />
            ))}
          </tbody>
        ))}
      </Table>
    </Panel>
  );
}
