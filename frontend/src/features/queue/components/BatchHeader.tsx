import { ButtonLink } from "@/components/ui/ButtonLink";
import { FoldButton } from "@/components/ui/FoldButton";
import { MenuButton, type MenuItem } from "@/components/ui/MenuButton";
import type { QueueBatch } from "@/lib/api/types";
import { isUploadRun, liveNotes } from "../queueBatches";
import { QUEUE_TEXT } from "../strings";

const words = QUEUE_TEXT.batches;

export interface BatchHeaderActions {
  canVoid: boolean;
  reviewHref: (noteId: string) => string;
  onToggle: (batchId: string) => void;
  onRename: (batch: QueueBatch) => void;
  onVoid: (batch: QueueBatch) => void;
}

interface BatchHeaderProps {
  batch: QueueBatch;
  open: boolean;
  bodyId: string;
  actions: BatchHeaderActions;
}

function batchMenu(batch: QueueBatch, actions: BatchHeaderActions): MenuItem[] {
  if (!isUploadRun(batch)) return [];
  const live = liveNotes(batch);
  const rename: MenuItem = { key: "rename", label: words.rename, onSelect: () => actions.onRename(batch) };
  const voidAll: MenuItem = { key: "void", label: words.voidAll(live), tone: "danger", onSelect: () => actions.onVoid(batch) };
  return [...(batch.renamable ? [rename] : []), ...(actions.canVoid && live > 0 ? [voidAll] : [])];
}

export function BatchHeader({ batch, open, bodyId, actions }: BatchHeaderProps) {
  const items = batchMenu(batch, actions);
  return (
    <div className={`flex flex-wrap items-center gap-x-2 bg-group-row pr-3 ${open ? "border-b border-hairline" : ""}`}>
      <h2 className="m-0 min-w-0 flex-1 basis-72 text-body font-normal">
        <FoldButton open={open} controls={open ? bodyId : undefined} onToggle={() => actions.onToggle(batch.id)} className="px-4 py-3.5">
          <span className="text-headline font-semibold">{batch.name}</span>
          <span className="text-subhead text-secondary tabular-nums">{words.counts(batch)}</span>
        </FoldButton>
      </h2>
      <div className="flex items-center gap-1.5 py-2 pl-4">
        {batch.next_note_id ? (
          <ButtonLink href={actions.reviewHref(batch.next_note_id)} size="sm" aria-label={words.reviewLabel(batch.name)}>
            {words.review}
          </ButtonLink>
        ) : null}
        {items.length > 0 ? <MenuButton label={words.actions(batch.name)} items={items} /> : null}
      </div>
    </div>
  );
}
