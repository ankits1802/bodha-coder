import Link from "next/link";
import type { ReactNode } from "react";
import { batchCounts, type BatchCounts } from "@/components/shared/batchProgress";
import { EmptyState } from "@/components/ui/EmptyState";
import { Panel } from "@/components/ui/Panel";
import { ProgressBar } from "@/components/ui/ProgressBar";
import { SectionHeader } from "@/components/ui/SectionHeader";
import { StatusDot } from "@/components/ui/StatusDot";
import { placeName, type PlaceNames } from "@/hooks/usePlaceNames";
import type { BatchProgress, MoreBatches } from "@/lib/api/types";
import { formatCalendarDay, formatCount } from "@/lib/format";
import { queueBatchPath } from "@/lib/paths";
import { TODAY_TEXT } from "../strings";

const LINK = "text-subhead font-medium text-label underline";

interface BeingReadProps {
  batches: BatchProgress[];
  more: MoreBatches | null;
  placeNames: PlaceNames;
  canUpload: boolean;
  canOpenQueue: boolean;
}

function ReadState({ counts, link }: { counts: BatchCounts; link: ReactNode }) {
  if (counts.failed > 0) {
    return (
      <span className="flex flex-wrap items-center justify-between gap-3">
        <StatusDot tone="bad">{TODAY_TEXT.failed(formatCount(counts.failed))}</StatusDot>
        {link}
      </span>
    );
  }
  const text = counts.pending === 0 ? TODAY_TEXT.done : TODAY_TEXT.reading(formatCount(counts.pending));
  return <span className="text-footnote text-secondary">{text}</span>;
}

function ProgressRow({ name, counts, children }: { name: string; counts: BatchCounts; children: ReactNode }) {
  const complete = counts.pending === 0 && counts.failed === 0;
  return (
    <li className="flex flex-col gap-2 px-4.5 py-3.5">
      <span className="flex justify-between gap-3">
        <span className="font-medium">{name}</span>
        <span className="text-secondary tabular-nums">
          {TODAY_TEXT.progress(formatCount(counts.finished), formatCount(counts.total))}
        </span>
      </span>
      <ProgressBar label={TODAY_TEXT.progressLabel(name)} value={counts.finished} max={counts.total} tone={complete ? "ok" : "neutral"} />
      {children}
    </li>
  );
}

function BatchRow({ batch, placeNames, canOpenQueue }: { batch: BatchProgress; placeNames: PlaceNames; canOpenQueue: boolean }) {
  const counts = batchCounts(batch);
  const place = placeName(placeNames, batch.place_code) ?? batch.place_code;
  const link = canOpenQueue ? (
    <Link href={queueBatchPath(batch.run_id, { project: batch.project_id })} className={LINK}>
      {TODAY_TEXT.openQueue}
    </Link>
  ) : null;
  return (
    <ProgressRow name={TODAY_TEXT.batchName(batch.provider_name, place, formatCalendarDay(batch.service_date))} counts={counts}>
      <ReadState counts={counts} link={link} />
    </ProgressRow>
  );
}

function MoreRow({ more, canUpload }: { more: MoreBatches; canUpload: boolean }) {
  const counts = batchCounts(more);
  return (
    <ProgressRow name={TODAY_TEXT.moreBatches(formatCount(more.batches))} counts={counts}>
      <span className="flex flex-wrap items-center justify-between gap-3">
        <ReadState counts={counts} link={null} />
        {canUpload ? (
          <Link href="/upload" className={LINK}>
            {TODAY_TEXT.allUploads}
          </Link>
        ) : null}
      </span>
    </ProgressRow>
  );
}

export function BeingRead({ batches, more, placeNames, canUpload, canOpenQueue }: BeingReadProps) {
  return (
    <section aria-labelledby="today-being-read" className="flex min-w-0 flex-[2_1_22rem] flex-col gap-3">
      <SectionHeader
        id="today-being-read"
        title={TODAY_TEXT.beingRead}
        actions={
          canUpload ? (
            <Link href="/upload" className="text-body text-secondary hover:underline">
              {TODAY_TEXT.uploadMore}
            </Link>
          ) : null
        }
      />
      <Panel as="div">
        {batches.length === 0 ? (
          <EmptyState title={TODAY_TEXT.noBatches} />
        ) : (
          <ul className="m-0 list-none divide-y divide-hairline p-0">
            {batches.map((batch) => (
              <BatchRow key={batch.id} batch={batch} placeNames={placeNames} canOpenQueue={canOpenQueue} />
            ))}
            {more ? <MoreRow more={more} canUpload={canUpload} /> : null}
          </ul>
        )}
      </Panel>
    </section>
  );
}
