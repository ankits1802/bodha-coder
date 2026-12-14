import { InlineAlert } from "@/components/ui/InlineAlert";
import type { BatchRefusal, VoidedBatch } from "@/lib/api/types";
import { BATCH_VOID_TEXT } from "./strings";

const words = BATCH_VOID_TEXT;
const REFUSALS: readonly BatchRefusal[] = ["exported", "reading", "provider_request"];

export function BatchVoidOutcome({ outcome, className = "px-4 pb-3" }: { outcome: VoidedBatch; className?: string }) {
  const refused = REFUSALS.map((reason) => ({ reason, count: outcome.refused.filter((note) => note.reason === reason).length }));
  const nothingLeft = outcome.voided.length === 0 && outcome.refused.length === 0;
  return (
    <div className={`flex flex-col gap-2 ${className}`}>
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
