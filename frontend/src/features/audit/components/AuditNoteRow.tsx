"use client";

import Link from "next/link";
import { useId, useState } from "react";
import { Chevron } from "@/components/ui/Chevron";
import { Td, Tr } from "@/components/ui/Table";
import type { AuditNote } from "@/lib/api/types";
import { FORMAT_WORDS, formatCalendarDay } from "@/lib/format";
import { notePath } from "@/lib/paths";
import { toRevert } from "../auditFacts";
import { AUDIT_TEXT } from "../strings";
import { WhyBreakdown } from "./WhyBreakdown";

const words = AUDIT_TEXT.notes;
const CODE = "tabular-nums";
export const NOTE_COLUMNS = 7;

function code(value: string | null): string {
  return value ?? FORMAT_WORDS.empty;
}

export function AuditNoteRow({ note }: { note: AuditNote }) {
  const [open, setOpen] = useState(false);
  const detailsId = useId();
  const day = formatCalendarDay(note.service_date, "year");
  const patient = note.patient_name ?? words.unnamed;
  return (
    <>
      <Tr>
        <Td className={CODE}>{day}</Td>
        <Td>
          <Link href={notePath(note.id)} className="font-medium hover:underline">
            {patient}
          </Link>
        </Td>
        <Td className={CODE}>{code(note.billed)}</Td>
        <Td className={`font-semibold ${CODE}`}>{code(note.bodha)}</Td>
        <Td className={`text-secondary ${CODE}`}>{code(note.coder)}</Td>
        <Td className={`text-right ${CODE}`}>{toRevert(note.difference)}</Td>
        <Td className="w-12 text-right">
          <button
            type="button"
            aria-expanded={open}
            aria-controls={detailsId}
            aria-label={words.detailsFor(patient, day)}
            onClick={() => setOpen(!open)}
            className="inline-flex size-8 cursor-pointer items-center justify-center rounded-control border-0 bg-transparent text-tertiary hover:bg-row-hover"
          >
            <Chevron direction="down" className={`flex-none transition-transform duration-300 motion-reduce:transition-none ${open ? "rotate-180" : ""}`} />
          </button>
        </Td>
      </Tr>
      <tr id={detailsId} hidden={!open}>
        <td colSpan={NOTE_COLUMNS} className="border-b border-hairline bg-muted-panel px-4 py-3">
          {open ? <WhyBreakdown noteId={note.id} why={note.why} /> : null}
        </td>
      </tr>
    </>
  );
}
