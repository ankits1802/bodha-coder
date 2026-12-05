"use client";

import { useState } from "react";
import { useQueryParams } from "@/hooks/useQueryParams";
import type { NoteDetail } from "@/lib/api/types";
import { ASK_OPEN, ASK_PARAM } from "@/lib/paths";
import { askableQuestions } from "@/components/shared/noteQuestions";
import type { ReviewPermissions } from "../permissions";
import type { Neighbours } from "../useNoteData";
import type { ReviewActions } from "../useReviewActions";
import { useDecisions } from "../useDecisions";
import { CommentsContext, useNoteComments } from "../useNoteComments";
import { useOverridePrompt } from "../useOverridePrompt";
import { QuoteFocusContext, useFocusedQuote } from "../quoteFocus";
import { useNoteEntries } from "../useNoteEntries";
import { useReviewShortcuts } from "../useReviewShortcuts";
import { ClaimBar } from "./ClaimBar";
import { NoteHeading } from "./NoteHeading";
import { NoteTools } from "./NoteTools";
import { NotePanel } from "./NotePanel";
import { ReviewDialogs, type OpenDialog } from "./ReviewDialogs";
import { ReviewPanel } from "./ReviewPanel";
import { StatusBanner } from "./StatusBanner";
import { SampleBar } from "./SampleBar";
import { SummaryPanel } from "./SummaryPanel";
import { DayBanner } from "@/components/shared/day-checks/DayBanner";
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
  const { detail, placeLabel, permissions, neighbours, onGo, onReplace, onReload, onComplianceDone } = props;
  const query = useQueryParams();
  const [dialog, setDialog] = useState<OpenDialog>(() => (permissions.ask && query.get(ASK_PARAM) === ASK_OPEN ? "ask" : null));
  const decisions = useDecisions(detail, onReplace, props.onDecided);
  const prompt = useOverridePrompt(decisions);
  const comments = useNoteComments(detail.note.id, permissions.seeRemovedComments);
  const quotes = useFocusedQuote();
  const entries = useNoteEntries(detail);
  const actions: ReviewActions = {
    ...props.actions,
    approve: async () => {
      await decisions.idle();
      await props.actions.approve();
    },
  };
  const questions = askableQuestions(detail.findings, detail.requests);
  const { previous, next } = neighbours;
  const openAsk = permissions.ask ? () => setDialog("ask") : null;

  function closeDialog(): void {
    setDialog(null);
    if (query.get(ASK_PARAM) !== null) query.update({ [ASK_PARAM]: null });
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
        <div data-usage-step="summary" className="flex w-full flex-col gap-6 px-4 pt-8 pb-10 sm:px-8">
          <NoteHeading note={detail.note} placeLabel={placeLabel} />
          <NoteTools
            note={detail.note}
            permissions={permissions}
            readAgainPending={actions.pending}
            onVisitType={(visitType) => void actions.changeVisitType(visitType)}
            onReadAgain={() => void actions.retry()}
            onChanged={onReload}
          />
          <StatusBanner
            note={detail.note}
            reason={detail.failure}
            onRetry={permissions.retry ? () => void actions.retry() : null}
            onReopen={permissions.reopen ? () => void actions.reopen() : null}
            retryPending={actions.pending}
            canRestore={permissions.restore}
            onRestored={onReload}
          />
          <SampleBar detail={detail} canCheck={permissions.approve} onChecked={onReload} />
          <SummaryPanel detail={detail} />
          <DayBanner noteId={detail.note.id} />
          <div className="flex flex-wrap items-start gap-6">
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
              supportedOpen={entries.supportedOpen}
              onSupportedOpen={entries.setSupportedOpen}
            />
          </div>
        </div>
        <ClaimBar
          detail={detail}
          permissions={permissions}
          actions={actions}
          questionCount={questions.length}
          onAsk={() => setDialog("ask")}
          onFlag={() => setDialog("flag")}
          onKeep={() => setDialog("keep")}
        />
        <div data-usage-step="dialog" className="contents">
          <ReviewDialogs
            open={dialog}
            detail={detail}
            questions={questions}
            onClose={closeDialog}
            onChanged={() => {
              closeDialog();
              onReload();
            }}
            onComplianceDone={onComplianceDone}
            gate={actions.signatureGate}
          />
          <SignatureGateDialog gate={actions.signatureGate} />
        </div>
      </QuoteFocusContext>
    </CommentsContext>
  );
}
