import { EmptyState } from "@/components/ui/EmptyState";
import { EmptyValue } from "@/components/ui/EmptyValue";
import { Panel, PanelHeader } from "@/components/ui/Panel";
import { Table, Td, Th, Tr } from "@/components/ui/Table";
import type { CostlyNote, CostlyNotes } from "@/lib/api/types";
import { formatCount, formatDateTime, formatMoney } from "@/lib/format";
import { HQ_TEXT } from "../strings";

const words = HQ_TEXT.spend.costly;
const NUMBER_CELL = "text-right whitespace-nowrap tabular-nums";
const NOTE_ID_LENGTH = 8;

interface CostlyNotesPanelProps {
  costly: CostlyNotes;
  showPractice: boolean;
}

function CostlyRow({ note, showPractice }: { note: CostlyNote; showPractice: boolean }) {
  return (
    <Tr>
      {showPractice ? <Td className="font-medium whitespace-nowrap">{note.practice_name}</Td> : null}
      <Td className="whitespace-nowrap">{note.provider_name}</Td>
      <Td className="tabular-nums text-secondary">{note.note_id.slice(0, NOTE_ID_LENGTH)}</Td>
      <Td className={NUMBER_CELL}>{formatCount(note.reads)}</Td>
      <Td className={NUMBER_CELL}>{formatCount(note.input_tokens)}</Td>
      <Td className={NUMBER_CELL}>{formatCount(note.output_tokens)}</Td>
      <Td className={`${NUMBER_CELL} font-medium`}>{formatMoney(note.cost_usd)}</Td>
      <Td className="whitespace-nowrap tabular-nums text-secondary">{note.last_read_at ? formatDateTime(note.last_read_at) : <EmptyValue />}</Td>
    </Tr>
  );
}

function CostlyTable({ costly, showPractice }: CostlyNotesPanelProps) {
  const columns = words.columns;
  return (
    <Table label={words.tableLabel} minWidth="lg">
      <thead>
        <tr>
          {showPractice ? <Th>{columns.practice}</Th> : null}
          <Th>{columns.provider}</Th>
          <Th>{columns.note}</Th>
          <Th className="text-right">{columns.readings}</Th>
          <Th className="text-right">{columns.input}</Th>
          <Th className="text-right">{columns.output}</Th>
          <Th className="text-right">{columns.cost}</Th>
          <Th>{columns.lastRead}</Th>
        </tr>
      </thead>
      <tbody>
        {costly.items.map((note) => (
          <CostlyRow key={note.note_id} note={note} showPractice={showPractice} />
        ))}
      </tbody>
    </Table>
  );
}

export function CostlyNotesPanel({ costly, showPractice }: CostlyNotesPanelProps) {
  const title = (
    <>
      {words.title} <span className="font-normal text-tertiary tabular-nums">{formatCount(costly.total)}</span>
    </>
  );
  const over = <span className="text-subhead text-secondary">{words.over(formatMoney(costly.threshold_usd))}</span>;
  return (
    <Panel aria-label={words.title}>
      <PanelHeader title={title} actions={over} />
      {costly.items.length === 0 ? (
        <EmptyState title={words.empty} />
      ) : (
        <CostlyTable costly={costly} showPractice={showPractice} />
      )}
      {costly.total > costly.items.length ? (
        <p className="m-0 border-t border-hairline px-4 py-2.5 text-footnote text-secondary tabular-nums">
          {words.shown(formatCount(costly.items.length), formatCount(costly.total))}
        </p>
      ) : null}
    </Panel>
  );
}
