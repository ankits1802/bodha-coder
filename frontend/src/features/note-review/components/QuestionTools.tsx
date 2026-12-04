import { Button } from "@/components/ui/Button";
import type { NoteDetail } from "@/lib/api/types";
import { askableQuestions } from "@/components/shared/noteQuestions";
import { REVIEW_TEXT } from "../strings";
import { RequestList, type RequestControls } from "./RequestList";

export interface QuestionToolsProps {
  onAsk: (() => void) | null;
  requests: RequestControls;
}

export function hasQuestionTools(detail: NoteDetail, tools: QuestionToolsProps): boolean {
  const askable = askableQuestions(detail.findings, detail.requests).length > 0;
  return (tools.onAsk !== null && askable) || detail.requests.length > 0;
}

export function QuestionTools({ detail, tools }: { detail: NoteDetail; tools: QuestionToolsProps }) {
  const askable = askableQuestions(detail.findings, detail.requests).length;
  return (
    <>
      {tools.onAsk && askable > 0 ? (
        <div className="flex justify-end border-t border-hairline px-5 py-3.5">
          <Button onClick={tools.onAsk}>{REVIEW_TEXT.actions.askForAddendum}</Button>
        </div>
      ) : null}
      <RequestList noteId={detail.note.id} requests={detail.requests} controls={tools.requests} />
    </>
  );
}
