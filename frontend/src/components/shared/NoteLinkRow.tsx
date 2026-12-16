import type { ReactNode } from "react";
import { LinkRow } from "@/components/ui/LinkRow";
import { StatusDot } from "@/components/ui/StatusDot";
import { placeName, type PlaceNames } from "@/hooks/usePlaceNames";
import { urlFor } from "@/lib/api/client";
import type { Lane, QueueRow } from "@/lib/api/types";
import { formatCalendarDay, formatDueIn } from "@/lib/format";
import { notePath } from "@/lib/paths";
import { noteStatus } from "./noteStatus";
import { SHARED_TEXT } from "./strings";

interface NoteLinkRowProps {
  row: QueueRow;
  lane: Lane;
  placeNames: PlaceNames;
  codes?: ReactNode;
}

export function NoteLinkRow({ row, lane, placeNames, codes }: NoteLinkRowProps) {
  const status = noteStatus(row);
  const words = SHARED_TEXT.noteRow;
  return (
    <li>
      <LinkRow href={urlFor(notePath(row.id), { lane })}>
        <span className="flex min-w-0 flex-1 basis-48 flex-col gap-0.5">
          <span className="truncate text-body-lg font-semibold">{row.patient_name ?? row.file_name}</span>
          <span className="text-subhead text-secondary">{words.meta(row.provider_name, placeName(placeNames, row.place_code) ?? row.place_code, formatCalendarDay(row.service_date))}</span>
        </span>
        {codes}
        <StatusDot tone={status.tone} className="sm:w-37.5">
          {status.label}
        </StatusDot>
        <span className="w-11 text-right text-subhead text-secondary tabular-nums">
          <span className="sr-only">{words.dueIn} </span>
          {formatDueIn(row.due_at).text}
        </span>
      </LinkRow>
    </li>
  );
}
