"use client";

import type { ReactNode } from "react";
import { Button } from "@/components/ui/Button";
import { ButtonLink } from "@/components/ui/ButtonLink";
import { InlineAlert } from "@/components/ui/InlineAlert";
import type { UploadResult } from "@/lib/api/types";
import { canReach } from "@/lib/roles";
import { useSession } from "@/lib/session/useSession";
import { UPLOAD_TEXT } from "../strings";
import { useFocusWhen } from "../useFocusWhen";
import { batchQueueHref } from "../uploadHistory";
import { refusalLine, type RefusedFile } from "../uploadLimits";

export const NAMES_LISTED = 5;

interface UploadOutcome {
  result: UploadResult;
  refused?: readonly RefusedFile[];
  unrecorded?: boolean;
}

type UploadDoneProps = UploadOutcome & ({ onMore: () => void; actions?: never } | { actions: ReactNode; onMore?: never });

function LeftOut({ names, listed, counted }: { names: string[]; listed: (names: string) => string; counted: (count: number) => string }) {
  if (names.length === 0) return null;
  return <InlineAlert tone="warn">{names.length > NAMES_LISTED ? counted(names.length) : listed(names.join(", "))}</InlineAlert>;
}

function RefusedFiles({ files }: { files: readonly RefusedFile[] }) {
  if (files.length === 0) return null;
  if (files.length > NAMES_LISTED) return <InlineAlert tone="bad">{UPLOAD_TEXT.done.refusedCount(files.length)}</InlineAlert>;
  return (
    <InlineAlert tone="bad">
      <span className="flex flex-col gap-0.5">
        {files.map((file, index) => (
          <span key={`${file.name}-${index}`}>{refusalLine(file)}</span>
        ))}
      </span>
    </InlineAlert>
  );
}

function NextSteps({ result, onMore }: { result: UploadResult; onMore?: () => void }) {
  const words = UPLOAD_TEXT.done;
  const { user } = useSession();
  const accepted = result.accepted.length;
  const batch = accepted > 0 && canReach(user, "queue") ? result.run_id : null;
  return (
    <>
      {accepted > 0 ? (
        <ButtonLink href={batch ? batchQueueHref(batch) : "/today"} variant="primary">
          {batch ? words.queue : words.today}
        </ButtonLink>
      ) : null}
      <Button variant={accepted > 0 ? "secondary" : "primary"} onClick={onMore}>
        {words.more}
      </Button>
    </>
  );
}

export function UploadDone({ result, refused = [], unrecorded = false, onMore, actions }: UploadDoneProps) {
  const words = UPLOAD_TEXT.done;
  const heading = useFocusWhen<HTMLHeadingElement>(true);
  const accepted = result.accepted.length;
  return (
    <section className="flex flex-col gap-4">
      <h2 ref={heading} tabIndex={-1} className="text-headline font-semibold outline-none">
        {words.title}
      </h2>
      {accepted > 0 ? <InlineAlert tone="ok">{words.accepted(accepted)}</InlineAlert> : null}
      <LeftOut names={result.duplicates} listed={words.duplicates} counted={words.duplicateCount} />
      <LeftOut names={result.same_visits} listed={words.sameVisits} counted={words.sameVisitCount} />
      <LeftOut names={result.outside_codes} listed={words.outsideCodes} counted={words.outsideCodeCount} />
      <RefusedFiles files={refused} />
      {unrecorded ? <InlineAlert tone="warn">{words.unrecorded}</InlineAlert> : null}
      <div className="flex flex-wrap gap-2.5">{actions ?? <NextSteps result={result} onMore={onMore} />}</div>
    </section>
  );
}
