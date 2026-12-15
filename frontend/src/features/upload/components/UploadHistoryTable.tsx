import Link from "next/link";
import { batchCounts } from "@/components/shared/batchProgress";
import { StatusDot } from "@/components/ui/StatusDot";
import { Table, Td, Th, Tr } from "@/components/ui/Table";
import { placeName, type PlaceNames } from "@/hooks/usePlaceNames";
import type { UploadedBatch } from "@/lib/api/types";
import { formatCalendarDay, formatCount, formatDateTime } from "@/lib/format";
import { UPLOAD_TEXT } from "../strings";
import { batchQueueHref, uploadStatus } from "../uploadHistory";
import { BatchActions } from "./BatchActions";

interface UploadHistoryTableProps {
  batches: UploadedBatch[];
  placeNames: PlaceNames;
  linked: boolean;
  onVoid?: (batch: UploadedBatch) => void;
}

interface HistoryRowProps extends Omit<UploadHistoryTableProps, "batches"> {
  batch: UploadedBatch;
}

const words = UPLOAD_TEXT.history;

function HistoryRow({ batch, placeNames, linked, onVoid }: HistoryRowProps) {
  const status = uploadStatus(batch);
  const day = formatCalendarDay(batch.service_date);
  return (
    <Tr>
      <Td className="whitespace-nowrap text-secondary tabular-nums">
        <time dateTime={batch.created_at}>{formatDateTime(batch.created_at)}</time>
      </Td>
      <Td>
        {linked ? (
          <Link
            href={batchQueueHref(batch.run_id, batch.project_id)}
            aria-label={words.openBatch(batch.provider_name, day)}
            className="font-medium underline-offset-2 hover:underline"
          >
            {batch.provider_name}
          </Link>
        ) : (
          <span className="font-medium">{batch.provider_name}</span>
        )}
      </Td>
      <Td className="whitespace-nowrap tabular-nums">{day}</Td>
      <Td className="text-secondary">{placeName(placeNames, batch.place_code)}</Td>
      <Td className="text-secondary">{batch.uploaded_by}</Td>
      <Td className="text-right tabular-nums">{formatCount(batchCounts(batch).total)}</Td>
      <Td>
        <StatusDot tone={status.tone}>{status.label}</StatusDot>
      </Td>
      {onVoid ? (
        <Td className="w-12 py-1.5 text-right">
          <BatchActions batch={batch} onVoid={onVoid} />
        </Td>
      ) : null}
    </Tr>
  );
}

export function UploadHistoryTable({ batches, placeNames, linked, onVoid }: UploadHistoryTableProps) {
  const columns = words.columns;
  return (
    <Table label={words.tableLabel} minWidth="lg">
      <thead>
        <tr>
          <Th>{columns.uploaded}</Th>
          <Th>{columns.provider}</Th>
          <Th>{columns.seen}</Th>
          <Th>{columns.place}</Th>
          <Th>{columns.by}</Th>
          <Th className="text-right">{columns.notes}</Th>
          <Th>{columns.status}</Th>
          {onVoid ? (
            <Th>
              <span className="sr-only">{words.actions}</span>
            </Th>
          ) : null}
        </tr>
      </thead>
      <tbody>
        {batches.map((batch) => (
          <HistoryRow key={batch.id} batch={batch} placeNames={placeNames} linked={linked} onVoid={onVoid} />
        ))}
      </tbody>
    </Table>
  );
}
