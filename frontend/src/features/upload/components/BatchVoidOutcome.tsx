import { InlineAlert } from "@/components/ui/InlineAlert";
import type { BatchRefusal, VoidedBatch } from "@/lib/api/types";
import { UPLOAD_TEXT } from "../strings";

const words = UPLOAD_TEXT.voidBatch;
const REFUSALS: readonly BatchRefusal[] = ["exported", "reading", "provider_request"];

export function BatchVoidOutcome({ outcome }: { outcome: VoidedBatch }) {
  const refused = REFUSALS.map((reason) => ({ reason, count: outcome.refused.filter((note) => note.reason === reason).length }));
  const nothingLeft = outcome.voided.length === 0 && outcome.refused.length === 0;
  return (
    <div className="flex flex-col gap-2 px-4 pb-3">
      {outcome.voided.length > 0 ? <InlineAlert tone="ok">{words.voided(outcome.voided.length)}</InlineAlert> : null}
      {nothingLeft ? <InlineAlert tone="ok">{words.alreadyVoided}</InlineAlert> : null}
      {refused.map(({ reason, count }) =>
        count > 0 ? (
          <InlineAlert key={reason} tone="warn">
            {words.refused[reason](count)}
          </InlineAlert>
        ) : null,
      )}
    </div>
  );
}
