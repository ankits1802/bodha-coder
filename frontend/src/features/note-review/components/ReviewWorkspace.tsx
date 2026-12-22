"use client";

import { useRef, useState } from "react";
import { useQueryParams } from "@/hooks/useQueryParams";
import type { NoteDetail } from "@/lib/api/types";
import { ASK_OPEN, ASK_PARAM } from "@/lib/paths";
import { askableQuestions } from "@/components/shared/noteQuestions";
import { askCount, includedFixes, noteFixes } from "../fixChoices";
import { SectionsContext, useOpenSections } from "../openSections";
import type { ReviewPermissions } from "../permissions";
import { reviewView } from "../reviewView";
import type { Neighbours, Step } from "../useNoteData";
import type { ReviewActions } from "../useReviewActions";
import { afterDecisions } from "../decisionGate";
import { useDecisions } from "../useDecisions";
import { useFixChoices } from "../useFixChoices";
import { CommentsContext, useNoteComments } from "../useNoteComments";
import { useOverridePrompt } from "../useOverridePrompt";
import { QuoteFocusContext, useFocusedQuote } from "../quoteFocus";
import { useNoteEntries } from "../useNoteEntries";
import { useReviewShortcuts } from "../useReviewShortcuts";
import { useCompactHeader } from "../useCompactHeader";
import { useReviewPane } from "../useReviewPane";
import { ClaimBar } from "./ClaimBar";
import { NotePanel } from "./NotePanel";
import { PaneSlot, PaneSwitch } from "./PaneSwitch";
import { ReviewDialogs, type OpenDialog } from "./ReviewDialogs";
import { ReviewHeader } from "./ReviewHeader";
import { ReviewPanel } from "./ReviewPanel";
import { SignatureGateDialog } from "@/components/shared/signature/SignatureDialog";

interface ReviewWorkspaceProps {
  detail: NoteDetail;
  placeLabel: string;
  permissions: ReviewPermissions;
  actions: ReviewActions;
  neighbours: Neighbours;
  onGo: (step: Step) => void;
  onReplace: (detail: NoteDetail) => void;
  onReload: () => void;
  onMovedOn: (message: string) => void;
  onComplianceDone: (message: string) => void;
  onDecided: (count: number) => void;
}

export function ReviewWorkspace(props: ReviewWorkspaceProps) {
  const { detail, permissions, neighbours, onGo, onReplace, onReload, onComplianceDone } = props;
  const query = useQueryParams();
  const view = reviewView({ filter: query.get("filter"), tab: query.get("tab"), history: query.get("history") });
  const [dialog, setDialog] = useState<OpenDialog>(() => (permissions.ask && query.get(ASK_PARAM) === ASK_OPEN ? "ask" : null));
  const decisions = useDecisions(detail, onReplace, props.onDecided);
  const prompt = useOverridePrompt(decisions);
  const comments = useNoteComments(detail.note.id, permissions.seeRemovedComments);
  const quotes = useFocusedQuote();
  const pane = useReviewPane(quotes.api);
  const sections = useOpenSections(detail);
  const entries = useNoteEntries(detail, view.tab, sections);
  const actions = afterDecisions(props.actions, decisions);
  const saving = decisions.savingKey !== null;
  const questions = askableQuestions(detail.findings, detail.requests);
  const fixes = useFixChoices(detail.note.id, onReplace);
  const included = includedFixes(noteFixes(detail));
  const { previous, next } = neighbours;
  const top = useRef<HTMLDivElement>(null);
  const panes = useRef<HTMLDivElement>(null);
  const header = useCompactHeader(panes, top);
  const openAsk = permissions.ask ? () => setDialog("ask") : null;

  function closeDialog(): void {
    setDialog(null);
    if (query.get(ASK_PARAM) !== null) query.update({ [ASK_PARAM]: null });
  }

  useReviewShortcuts({
    nextNote: next ? () => onGo(next) : undefined,
    previousNote: previous ? () => onGo(previous) : undefined,
    approve: permissions.approve && !prompt.pending && !actions.pending && !saving ? () => void actions.approve() : undefined,
    askProvider: openAsk ?? undefined,
  });

  return (
    <CommentsContext value={comments}>
      <QuoteFocusContext value={pane.quotes}>
        <SectionsContext value={sections}>
          <div ref={top} className="contents">
            <ReviewHeader
              detail={detail}
              placeLabel={props.placeLabel}
              permissions={permissions}
              actions={actions}
              compact={header.compact}
              onExpand={header.expand}
              onReload={onReload}
            />
          </div>
          <PaneSwitch panes={pane} />
          <div ref={panes} className="flex flex-col border-separator lg:min-h-0 lg:border-t lg:flex-1 lg:flex-row">
            <PaneSlot pane="note" shown={pane.pane}>
              <NotePanel
                texts={detail.texts}
                findings={detail.findings}
                pdf={{ noteId: detail.note.id, openPending: actions.pdfPending, onOpen: actions.openPdf }}
                focused={quotes.focused}
                shown={entries.shown}
                onShow={(entry) => {
                  pane.toFindings();
                  entries.show(entry);
                }}
              />
            </PaneSlot>
            <PaneSlot pane="findings" shown={pane.pane}>
              <ReviewPanel
                detail={detail}
                permissions={permissions}
                actions={actions}
                decisions={decisions}
                prompt={prompt}
                onReplace={onReplace}
                view={view}
                onView={query.update}
                entries={entries}
                fixes={fixes}
              />
            </PaneSlot>
          </div>
          <ClaimBar
            detail={detail}
            permissions={permissions}
            actions={{ ...actions, pending: actions.pending || saving }}
            questionCount={askCount(questions.length, included)}
            onAsk={() => setDialog("ask")}
            onFlag={() => setDialog("flag")}
            onKeep={() => setDialog("keep")}
          />
          <div data-usage-step="dialog" className="contents">
            <ReviewDialogs
              open={dialog}
              detail={detail}
              questions={questions}
              fixes={included}
              onClose={closeDialog}
              onChanged={() => {
                closeDialog();
                onReload();
              }}
              onMovedOn={props.onMovedOn}
              onComplianceDone={onComplianceDone}
              gate={actions.signatureGate}
              saved={decisions.saved}
              claimVersion={decisions.claimVersion}
            />
            <SignatureGateDialog gate={actions.signatureGate} />
          </div>
        </SectionsContext>
      </QuoteFocusContext>
    </CommentsContext>
  );
}
