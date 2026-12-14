import type { Finding, NoteDetail } from "@/lib/api/types";
import type { DecisionProps } from "./components/DecidableRow";
import type { QuestionToolsProps } from "./components/QuestionTools";
import type { FixChoices } from "./fixChoices";
import type { ReviewPermissions } from "./permissions";
import type { ReviewGroups } from "./reviewList";
import type { Blocker } from "./reviewTabs";
import type { ReviewTab } from "./reviewView";

export interface BilledEditing {
  editing: boolean;
  onEditing: (editing: boolean) => void;
  onSaved: (detail: NoteDetail) => void;
}

export interface SupportedAccept {
  toAccept: Finding[];
  onAcceptAll: (() => void) | null;
  pending: boolean;
}

export interface ReviewTabProps {
  detail: NoteDetail;
  groups: ReviewGroups;
  permissions: ReviewPermissions;
  decision: DecisionProps;
  questions: QuestionToolsProps;
  billed: BilledEditing;
  supported: SupportedAccept;
  onFocusFinding: (key: string) => void;
  onReveal: (item: Blocker) => void;
  onReplace: (detail: NoteDetail) => void;
  onTab: (tab: ReviewTab) => void;
  onEditCodes: (() => void) | null;
  fixes: FixChoices;
}
