import { ButtonLink } from "@/components/ui/ButtonLink";
import { MenuButton, type MenuItem } from "@/components/ui/MenuButton";
import type { QueueBatch } from "@/lib/api/types";
import { isUploadRun, liveNotes } from "../queueBatches";
import type { QueueSection } from "../queueSections";
import { QUEUE_TEXT } from "../strings";
import type { QueueGrouping } from "../useQueueFilters";

const words = QUEUE_TEXT.batches;

export interface QueueSectionActions {
  grouping: QueueGrouping;
  canVoid: boolean;
  reviewHref: (noteId: string, sectionId: string) => string;
  onToggle: (sectionId: string) => void;
  onRename: (batch: QueueBatch) => void;
  onVoid: (batch: QueueBatch) => void;
}

function batchMenu(batch: QueueBatch | null, actions: QueueSectionActions): MenuItem[] {
  if (!batch || !isUploadRun(batch)) return [];
  const live = liveNotes(batch);
  const rename: MenuItem = { key: "rename", label: words.rename, onSelect: () => actions.onRename(batch) };
  const voidAll: MenuItem = { key: "void", label: words.voidAll(live), tone: "danger", onSelect: () => actions.onVoid(batch) };
  return [...(batch.renamable ? [rename] : []), ...(actions.canVoid && live > 0 ? [voidAll] : [])];
}

export function SectionActions({ section, actions }: { section: QueueSection; actions: QueueSectionActions }) {
  const items = batchMenu(section.batch, actions);
  const review = QUEUE_TEXT.sections.review[actions.grouping];
  return (
    <>
      {section.next_note_id ? (
        <ButtonLink href={actions.reviewHref(section.next_note_id, section.id)} size="sm" aria-label={review.label(section.name)}>
          {review.text}
        </ButtonLink>
      ) : null}
      {items.length > 0 ? <MenuButton label={words.actions(section.name)} items={items} /> : null}
    </>
  );
}
