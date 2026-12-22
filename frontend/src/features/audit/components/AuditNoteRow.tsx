"use client";

import Link from "next/link";
import { useId, useState } from "react";
import { FoldChevron } from "@/components/ui/Chevron";
import { StatusDot } from "@/components/ui/StatusDot";
import { Td, Tr } from "@/components/ui/Table";
import type { AuditNote } from "@/lib/api/types";
import { FORMAT_WORDS, formatCalendarDay } from "@/lib/format";
import { auditNoteHref, outcomeView, toRevert } from "../auditFacts";
import { AUDIT_TEXT } from "../strings";
import { WhyBreakdown } from "./WhyBreakdown";

const words = AUDIT_TEXT.notes;
const CODE = "tabular-nums whitespace-nowrap";
export const NOTE_COLUMNS = 9;

function code(value: string | null): string {
  return value ?? FORMAT_WORDS.empty;
}

function AuditedCell({ note }: { note: AuditNote }) {
  if (note.audited) return <Td label={words.columns.audited} className={`font-semibold ${CODE}`}>{code(note.audited_level)}</Td>;
  return (
    <Td label={words.columns.audited} className={CODE}>
      {note.bodha ? (
        <>
          {note.bodha} <span className="text-footnote text-secondary">{words.notYetAudited}</span>
        </>
      ) : (
        FORMAT_WORDS.empty
      )}
    </Td>
  );
}

export function AuditNoteRow({ note, projectId }: { note: AuditNote; projectId: string }) {
  const [open, setOpen] = useState(false);
  const detailsId = useId();
  const day = formatCalendarDay(note.service_date, "year");
  const patient = note.patient_name ?? words.unnamed;
  const status = outcomeView(note);
  return (
    <>
      <Tr>
        <Td className={CODE}>{day}</Td>
        <Td part="title" className="whitespace-nowrap order-first">
          <Link href={auditNoteHref(note.id, projectId)} className="font-medium hover:underline">
            {patient}
          </Link>
        </Td>
        <Td label={words.columns.billed} className={CODE}>{code(note.billed)}</Td>
        <Td className="whitespace-nowrap">
          <StatusDot tone={status.tone}>{status.label}</StatusDot>
        </Td>
        <AuditedCell note={note} />
        <Td label={words.columns.bodha} className={`text-secondary ${CODE}`}>{code(note.bodha)}</Td>
        <Td label={words.columns.coder} className={`text-secondary ${CODE}`}>{code(note.coder)}</Td>
        <Td label={words.columns.revert} className={`text-right ${CODE}`}>{toRevert(note.difference)}</Td>
        <Td part="menu" className="w-12 text-right">
          <button
            type="button"
            aria-expanded={open}
            aria-controls={detailsId}
            aria-label={words.detailsFor(patient, day)}
            onClick={() => setOpen(!open)}
            className="inline-flex size-8 cursor-pointer items-center justify-center rounded-control border-0 bg-transparent text-tertiary hover:bg-row-hover"
          >
            <FoldChevron open={open} />
          </button>
        </Td>
      </Tr>
      <tr id={detailsId} hidden={!open}>
        <td data-cell="open" colSpan={NOTE_COLUMNS} className="border-b border-hairline bg-muted-panel px-4 py-3">
          {open ? <WhyBreakdown href={auditNoteHref(note.id, projectId)} why={note.why} /> : null}
        </td>
      </tr>
    </>
  );
}
