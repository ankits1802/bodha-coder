import { Button } from "@/components/ui/Button";
import type { NoteDetail } from "@/lib/api/types";
import { REVIEW_TEXT } from "../strings";
import { RequestList, type RequestControls } from "./RequestList";

export interface QuestionToolsProps {
  onAsk: (() => void) | null;
  requests: RequestControls;
}

export function hasQuestionTools(detail: NoteDetail, tools: QuestionToolsProps, count: number): boolean {
  return (tools.onAsk !== null && count > 0) || detail.requests.length > 0;
}

export function QuestionTools({ detail, tools, count }: { detail: NoteDetail; tools: QuestionToolsProps; count: number }) {
  return (
    <>
      {tools.onAsk && count > 0 ? (
        <div className="flex justify-end">
          <Button onClick={tools.onAsk}>{REVIEW_TEXT.actions.askCount(count)}</Button>
        </div>
      ) : null}
      <RequestList noteId={detail.note.id} requests={detail.requests} controls={tools.requests} />
    </>
  );
}
