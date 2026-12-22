import { Button } from "@/components/ui/Button";
import { formatCount } from "@/lib/format";
import type { BulkAbilities } from "../queueRules";
import { QUEUE_TEXT } from "../strings";

export interface BulkHandlers {
  onClear: () => void;
  onApprove: () => void;
  onAssign: () => void;
  onVoid: () => void;
  onRemind: () => void;
}

interface BulkBarProps {
  count: number;
  abilities: BulkAbilities;
  pending: boolean;
  reminding: boolean;
  audit: boolean;
  handlers: BulkHandlers;
}

export function BulkBar({ count, abilities, pending, reminding, audit, handlers }: BulkBarProps) {
  if (count === 0) return null;
  const amount = formatCount(count);
  const busy = pending || reminding;
  return (
    <div
      role="region"
      aria-label={QUEUE_TEXT.selectionBar}
      className="sticky bottom-[max(1.25rem,var(--spacing-home))] z-10 flex max-w-full flex-wrap items-center gap-x-4 gap-y-2 self-center rounded-panel bg-surface py-2 pr-2 pl-5 shadow-float"
    >
      <span className="text-body">
        <span className="font-semibold">{QUEUE_TEXT.selected(amount)}</span>
        {abilities.approve ? <span className="text-secondary"> · {QUEUE_TEXT.allMatch}</span> : null}
      </span>
      <Button variant="plain" size="sm" onClick={handlers.onClear} disabled={busy}>
        {QUEUE_TEXT.clear}
      </Button>
      {abilities.void ? (
        <Button variant="danger" size="sm" onClick={handlers.onVoid} disabled={busy}>
          {QUEUE_TEXT.void(amount)}
        </Button>
      ) : null}
      {abilities.assign ? (
        <Button size="sm" onClick={handlers.onAssign} disabled={busy}>
          {QUEUE_TEXT.assign}
        </Button>
      ) : null}
      {abilities.remind ? (
        <Button size="sm" pending={reminding} disabled={pending} onClick={handlers.onRemind}>
          {QUEUE_TEXT.remindAll(amount)}
        </Button>
      ) : null}
      {abilities.approve ? (
        <Button variant="primary" size="sm" pending={pending} disabled={reminding} onClick={handlers.onApprove}>
          {audit ? QUEUE_TEXT.confirm(amount) : QUEUE_TEXT.approve(amount)}
        </Button>
      ) : null}
    </div>
  );
}
