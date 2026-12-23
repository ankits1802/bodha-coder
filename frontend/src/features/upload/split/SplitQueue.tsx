import { Button } from "@/components/ui/Button";
import { InlineAlert } from "@/components/ui/InlineAlert";
import { FilesToSplit } from "./FilesToSplit";
import { SPLIT_TEXT } from "./strings";
import type { FileSplit } from "./useFileSplit";

const words = SPLIT_TEXT.queue;

function ListFailed({ onRetry }: { onRetry: () => void }) {
  const retry = (
    <Button size="sm" onClick={onRetry}>
      {SPLIT_TEXT.view.retry}
    </Button>
  );
  return (
    <InlineAlert tone="bad" action={retry}>
      {words.listFailed}
    </InlineAlert>
  );
}

export function SplitQueue({ splitting, listed = true }: { splitting: FileSplit; listed?: boolean }) {
  return (
    <>
      {listed && splitting.listFailed ? <ListFailed onRetry={splitting.reload} /> : null}
      {listed ? <FilesToSplit files={splitting.waiting} onOpen={splitting.show} onChange={splitting.change} /> : null}
      {splitting.error ? <InlineAlert tone="bad">{splitting.error}</InlineAlert> : null}
    </>
  );
}
