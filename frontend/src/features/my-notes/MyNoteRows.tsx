import Link from "next/link";
import { patientLine } from "@/components/shared/patientLine";
import { Chevron } from "@/components/ui/Chevron";
import { Panel, PanelHeader } from "@/components/ui/Panel";
import { StatusDot } from "@/components/ui/StatusDot";
import type { MyNoteRow } from "@/lib/api/types";
import { formatCalendarDay, formatDateTime } from "@/lib/format";
import { myNotePath } from "@/lib/paths";
import { MY_NOTES_TEXT } from "./strings";

export type RowKind = "needsYou" | "waiting";

interface MyNoteRowsProps {
  kind: RowKind;
  rows: MyNoteRow[];
}

const EMPTY: Record<RowKind, string> = { needsYou: MY_NOTES_TEXT.nothingNeedsYou, waiting: MY_NOTES_TEXT.nothingWaiting };

export function askedFor(row: MyNoteRow): string {
  return row.purpose === "level_change" ? MY_NOTES_TEXT.visitLevel : MY_NOTES_TEXT.questions(row.questions);
}

function RowState({ kind, row }: { kind: RowKind; row: MyNoteRow }) {
  if (kind === "needsYou") return <StatusDot tone="warn">{MY_NOTES_TEXT.answerBy(formatDateTime(row.expires_at))}</StatusDot>;
  const signed = row.answered_at ? MY_NOTES_TEXT.signed(formatDateTime(row.answered_at)) : MY_NOTES_TEXT.readAgain;
  return <StatusDot tone="neutral">{signed}</StatusDot>;
}

function NoteRow({ kind, row }: { kind: RowKind; row: MyNoteRow }) {
  return (
    <li className="border-t border-hairline first:border-t-0">
      <Link href={myNotePath(row.note_id)} className="flex flex-wrap items-center gap-x-4 gap-y-2 px-4.5 py-3.5 hover:bg-row-hover">
        <span className="flex min-w-0 flex-1 basis-56 flex-col gap-0.5">
          <span className="text-body-lg font-semibold">{MY_NOTES_TEXT.visit(formatCalendarDay(row.service_date, "year"))}</span>
          <span className="text-subhead text-secondary">{patientLine(row)}</span>
        </span>
        <span className="text-subhead">{kind === "needsYou" ? askedFor(row) : MY_NOTES_TEXT.readAgain}</span>
        <RowState kind={kind} row={row} />
        <Chevron />
      </Link>
    </li>
  );
}

export function MyNoteRows({ kind, rows }: MyNoteRowsProps) {
  const title = kind === "needsYou" ? MY_NOTES_TEXT.needsYou : MY_NOTES_TEXT.waiting;
  return (
    <Panel aria-label={title}>
      <PanelHeader
        title={
          <>
            {title}
            <span className="ml-1.5 font-normal text-tertiary tabular-nums">{rows.length}</span>
          </>
        }
      />
      {rows.length === 0 ? (
        <p className="m-0 px-4.5 pb-4 text-body text-secondary">{EMPTY[kind]}</p>
      ) : (
        <ul className="m-0 list-none p-0">
          {rows.map((row) => (
            <NoteRow key={row.request_id} kind={kind} row={row} />
          ))}
        </ul>
      )}
    </Panel>
  );
}
