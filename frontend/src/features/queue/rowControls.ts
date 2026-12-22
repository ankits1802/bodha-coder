import type { User } from "@/lib/api/types";
import { canDo } from "@/lib/roles";
import type { RowControls } from "./components/QueueRowView";
import { selectsRows } from "./queueRules";
import type { QueueActions } from "./useQueueActions";
import type { QueueSelection } from "./useQueueSelection";

export interface NoteLinks {
  reviewHref: (noteId: string) => string;
  open: (href: string) => void;
}

export function rowControls(user: User, actions: QueueActions, selection: QueueSelection, { reviewHref, open }: NoteLinks): RowControls {
  return {
    reviewHref,
    member: user,
    selectable: selectsRows(user),
    canRemind: canDo(user.role, "ask"),
    remindingId: actions.remindingId,
    canRetry: canDo(user.role, "retry"),
    retryingId: actions.retryingId,
    onToggle: selection.toggle,
    onRemind: (id: string) => void actions.remindOne(id),
    onRetry: (id: string) => void actions.retryOne(id),
    onOpen: (id: string) => open(reviewHref(id)),
  };
}
