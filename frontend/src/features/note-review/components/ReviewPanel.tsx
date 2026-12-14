"use client";

import { useMemo, useState } from "react";
import { Button } from "@/components/ui/Button";
import { InlineAlert } from "@/components/ui/InlineAlert";
import { Tabs } from "@/components/ui/Tabs";
import type { QueryChanges } from "@/hooks/useQueryParams";
import type { NoteDetail } from "@/lib/api/types";
import { decisionOrder } from "../decisionFlow";
import type { FixChoices } from "../fixChoices";
import type { ReviewPermissions } from "../permissions";
import { reviewGroups, supportedToAccept } from "../reviewList";
import { SECTIONS, tabItems, tabRows, type Blocker } from "../reviewTabs";
import { historyChanges, tabChanges, type ReviewTab, type ReviewView } from "../reviewView";
import { REVIEW_TEXT } from "../strings";
import type { ReviewTabProps } from "../tabProps";
import { ALL_KEYS, type Decisions } from "../useDecisions";
import { useFindingFocus } from "../useFindingFocus";
import { useFindingKeys } from "../useFindingKeys";
import type { NoteEntries } from "../useNoteEntries";
import type { OverridePrompt } from "../useOverridePrompt";
import { decisionProps, useQuestionControls } from "../usePanelControls";
import type { ReviewActions } from "../useReviewActions";
import { useAnchor } from "../useAnchor";
import { useReveal } from "../useReveal";
import { HistoryDrawer } from "./HistoryDrawer";
import { ReviewTabBody } from "./ReviewTabBody";
import styles from "./review.module.css";

interface ReviewPanelProps {
  detail: NoteDetail;
  permissions: ReviewPermissions;
  actions: ReviewActions;
  decisions: Decisions;
  prompt: OverridePrompt;
  onReplace: (detail: NoteDetail) => void;
  onAsk: (() => void) | null;
  view: ReviewView;
  onView: (changes: QueryChanges) => void;
  entries: NoteEntries;
  fixes: FixChoices;
}

const BILLED_TAB: ReviewTab = "cdi";

const PANEL = "min-w-0 focus-visible:outline-offset-[-2px] lg:min-h-0 lg:flex-1 lg:overflow-y-auto lg:overscroll-contain";

export function ReviewPanel(props: ReviewPanelProps) {
  const { detail, permissions, decisions, prompt, view, onView, entries } = props;
  const [editingCodes, setEditingCodes] = useState(false);
  const groups = useMemo(() => reviewGroups(detail), [detail]);
  const focus = useFindingFocus(decisionOrder(tabRows(groups, view.tab)), entries.reach);
  const toAccept = permissions.decide ? supportedToAccept(groups) : [];
  const questions = useQuestionControls(props.actions, permissions, props.onAsk);
  const reveal = useReveal(view.tab, entries.open);

  function openBlocker(item: Blocker): void {
    showTab(item.tab);
    reveal(item);
  }

  function showTab(next: ReviewTab): void {
    if (next !== view.tab) onView(tabChanges(view, next));
  }

  function editCodes(): void {
    showTab(BILLED_TAB);
    entries.open(SECTIONS.billed);
    setEditingCodes(true);
  }

  useFindingKeys({ detail, permissions, focus, prompt, decisions, toAccept, onEditCodes: editCodes });
  useAnchor(view.anchor, () => onView(tabChanges(view, view.tab)));

  const tab: ReviewTabProps = {
    detail,
    groups,
    permissions,
    questions,
    decision: decisionProps(permissions, decisions, prompt, focus),
    billed: { editing: editingCodes, onEditing: setEditingCodes, onSaved: props.onReplace },
    supported: { toAccept, onAcceptAll: toAccept.length > 0 ? () => decisions.acceptAll(toAccept) : null, pending: decisions.savingKey === ALL_KEYS },
    onFocusFinding: focus.focusIn,
    onReveal: openBlocker,
    onReplace: props.onReplace,
    onTab: showTab,
    onEditCodes: permissions.decide ? editCodes : null,
    fixes: props.fixes,
  };
  const tabs = tabItems(detail, groups, view.tab);
  const history = (
    <Button variant="plain" size="sm" onClick={() => onView(historyChanges(view, true))}>
      {REVIEW_TEXT.historyOpen}
    </Button>
  );

  return (
    <section aria-label={REVIEW_TEXT.reviewLabel} data-usage-step="findings" className="flex min-w-0 flex-col bg-surface lg:min-h-0 lg:flex-[1.25_1_0]">
      <Tabs
        label={REVIEW_TEXT.tabsLabel}
        tabs={tabs}
        value={view.tab}
        onChange={(next) => onView(tabChanges(view, next))}
        headerClassName="flex flex-none items-center justify-between gap-3 px-4 pt-3.5 pb-2 sm:px-7"
        panelClassName={PANEL}
        actions={history}
      >
        {decisions.error ? (
          <div className="px-4 pt-4 sm:px-7">
            <InlineAlert tone="bad">{decisions.error}</InlineAlert>
          </div>
        ) : null}
        <div key={view.tab} className={`px-4 pt-5 pb-12 sm:px-7 ${styles.rise}`}>
          <ReviewTabBody tab={view.tab} props={tab} />
        </div>
      </Tabs>
      <div data-usage-step="history" className="contents">
        <HistoryDrawer open={view.history} detail={detail} onClose={() => onView(historyChanges(view, false))} />
      </div>
    </section>
  );
}
