"use client";

import { Button } from "@/components/ui/Button";
import { ButtonLink } from "@/components/ui/ButtonLink";
import { InlineAlert } from "@/components/ui/InlineAlert";
import type { UploadResult } from "@/lib/api/types";
import { UPLOAD_TEXT } from "../strings";
import { useFocusWhen } from "../useFocusWhen";
import { batchQueueHref } from "../uploadHistory";

export const NAMES_LISTED = 5;

interface UploadDoneProps {
  result: UploadResult;
  onMore: () => void;
}

export function UploadDone({ result, onMore }: UploadDoneProps) {
  const words = UPLOAD_TEXT.done;
  const heading = useFocusWhen<HTMLHeadingElement>(true);
  const accepted = result.accepted.length;
  const [only] = accepted > 0 && result.batch_ids.length === 1 ? result.batch_ids : [];
  return (
    <section className="flex flex-col gap-4">
      <h2 ref={heading} tabIndex={-1} className="text-headline font-semibold outline-none">
        {words.title}
      </h2>
      {accepted > 0 ? <InlineAlert tone="ok">{words.accepted(accepted)}</InlineAlert> : null}
      {result.duplicates.length > 0 ? (
        <InlineAlert tone="warn">
          {result.duplicates.length > NAMES_LISTED ? words.duplicateCount(result.duplicates.length) : words.duplicates(result.duplicates.join(", "))}
        </InlineAlert>
      ) : null}
      <div className="flex flex-wrap gap-2.5">
        {accepted > 0 ? (
          <ButtonLink href={only ? batchQueueHref(only) : "/today"} variant="primary">
            {only ? words.queue : words.today}
          </ButtonLink>
        ) : null}
        <Button variant={accepted > 0 ? "secondary" : "primary"} onClick={onMore}>
          {words.more}
        </Button>
      </div>
    </section>
  );
}
