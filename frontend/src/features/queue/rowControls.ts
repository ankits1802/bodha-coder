import type { User } from "@/lib/api/types";
import { canDo } from "@/lib/roles";
import type { RowControls } from "./components/QueueRowView";
import { selectsRows } from "./queueRules";
import type { QueueActions } from "./useQueueActions";
import type { QueueFilters } from "./useQueueFilters";
import type { QueueSelection } from "./useQueueSelection";

export function rowControls(user: User, filters: QueueFilters, actions: QueueActions, selection: QueueSelection): RowControls {
  return {
    lane: filters.lane,
    reason: filters.reason,
    project: filters.projectId,
    grouping: filters.grouping,
    member: user,
    selectable: selectsRows(user),
    canRemind: canDo(user.role, "ask"),
    remindingId: actions.remindingId,
    canRetry: canDo(user.role, "retry"),
    retryingId: actions.retryingId,
    onToggle: selection.toggle,
    onRemind: (id: string) => void actions.remindOne(id),
    onRetry: (id: string) => void actions.retryOne(id),
  };
}
