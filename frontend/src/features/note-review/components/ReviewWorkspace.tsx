"use client";

import { useState } from "react";
import { useQueryParams } from "@/hooks/useQueryParams";
import type { NoteDetail } from "@/lib/api/types";
import { ASK_OPEN, ASK_PARAM } from "@/lib/paths";
import { askableQuestions } from "@/components/shared/noteQuestions";
import { LEAVE_PARAM, fixChoices, includedFixes } from "../fixChoices";
import { SectionsContext, useOpenSections } from "../openSections";
import type { ReviewPermissions } from "../permissions";
import { reviewView } from "../reviewView";
import type { Neighbours } from "../useNoteData";
import type { ReviewActions } from "../useReviewActions";
import { useDecisions } from "../useDecisions";
import { CommentsContext, useNoteComments } from "../useNoteComments";
import { useOverridePrompt } from "../useOverridePrompt";
import { QuoteFocusContext, useFocusedQuote } from "../quoteFocus";
import { useNoteEntries } from "../useNoteEntries";
import { useReviewShortcuts } from "../useReviewShortcuts";
import { ClaimBar } from "./ClaimBar";
import { NotePanel } from "./NotePanel";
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
  onGo: (noteId: string) => void;
  onReplace: (detail: NoteDetail) => void;
  onReload: () => void;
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
  const sections = useOpenSections(detail);
  const entries = useNoteEntries(detail, view.tab, sections);
  const actions: ReviewActions = {
    ...props.actions,
    approve: async () => {
      await decisions.idle();
      await props.actions.approve();
    },
  };
  const questions = askableQuestions(detail.findings, detail.requests);
  const fixes = fixChoices(query);
  const included = includedFixes(detail.fixes, fixes.leftOut);
  const { previous, next } = neighbours;
  const openAsk = permissions.ask ? () => setDialog("ask") : null;

  function closeDialog(sent = false): void {
    setDialog(null);
    const changes = { ...(query.get(ASK_PARAM) !== null ? { [ASK_PARAM]: null } : {}), ...(sent ? { [LEAVE_PARAM]: null } : {}) };
    if (Object.keys(changes).length > 0) query.update(changes);
  }

  useReviewShortcuts({
    nextNote: next ? () => onGo(next) : undefined,
    previousNote: previous ? () => onGo(previous) : undefined,
    approve: permissions.approve && !prompt.pending ? () => void actions.approve() : undefined,
    askProvider: openAsk ?? undefined,
  });

  return (
    <CommentsContext value={comments}>
      <QuoteFocusContext value={quotes.api}>
        <SectionsContext value={sections}>
          <ReviewHeader detail={detail} placeLabel={props.placeLabel} permissions={permissions} actions={actions} onReload={onReload} />
          <div className="flex flex-col border-t border-separator lg:min-h-0 lg:flex-1 lg:flex-row">
            <NotePanel
              texts={detail.texts}
              findings={detail.findings}
              pdf={{ noteId: detail.note.id, openPending: actions.pdfPending, onOpen: actions.openPdf }}
              focused={quotes.focused}
              shown={entries.shown}
              onShow={entries.show}
            />
            <ReviewPanel
              detail={detail}
              permissions={permissions}
              actions={actions}
              decisions={decisions}
              prompt={prompt}
              onReplace={onReplace}
              onAsk={openAsk}
              view={view}
              onView={query.update}
              entries={entries}
              fixes={fixes}
            />
          </div>
          <ClaimBar
            detail={detail}
            permissions={permissions}
            actions={actions}
            questionCount={questions.length + included.length}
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
                closeDialog(true);
                onReload();
              }}
              onComplianceDone={onComplianceDone}
              gate={actions.signatureGate}
            />
            <SignatureGateDialog gate={actions.signatureGate} />
          </div>
        </SectionsContext>
      </QuoteFocusContext>
    </CommentsContext>
  );
}
