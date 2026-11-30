import { useEffect, useRef } from "react";
import { Button } from "@/components/ui/Button";
import { TextArea } from "@/components/ui/Input";
import { TextButton } from "@/components/ui/TextButton";
import { MAX_WRITTEN, type WrittenDraft } from "../askRequest";
import { REVIEW_TEXT } from "../strings";

interface WrittenQuestionListProps {
  written: WrittenDraft[];
  offset: number;
  showErrors: boolean;
  onChange: (written: WrittenDraft[]) => void;
  onAdd: () => void;
}

export function WrittenQuestionList({ written, offset, showErrors, onChange, onAdd }: WrittenQuestionListProps) {
  const words = REVIEW_TEXT.askDialog;
  const edit = (id: string, text: string) => onChange(written.map((draft) => (draft.id === id ? { ...draft, text } : draft)));
  const remove = (id: string) => onChange(written.filter((draft) => draft.id !== id));
  const last = useRef<HTMLTextAreaElement>(null);
  const shown = useRef(written.length);

  useEffect(() => {
    if (written.length > shown.current) last.current?.focus();
    shown.current = written.length;
  }, [written.length]);

  return (
    <div className="flex flex-col gap-2">
      {written.length > 0 ? (
        <ol className="m-0 list-none overflow-hidden rounded-panel bg-surface p-0 shadow-panel">
          {written.map((draft, index) => {
            const empty = draft.text.trim() === "";
            return (
              <li key={draft.id} className="flex flex-col gap-2 border-t border-hairline px-4 py-3.5 first:border-t-0">
                <TextArea
                  aria-label={words.wording(offset + index + 1)}
                  aria-invalid={showErrors && empty ? true : undefined}
                  value={draft.text}
                  ref={index === written.length - 1 ? last : undefined}
                  onChange={(event) => edit(draft.id, event.target.value)}
                  rows={2}
                />
                {showErrors && empty ? <span className="text-footnote text-bad-text">{words.emptyWording}</span> : null}
                <TextButton className="self-start" onClick={() => remove(draft.id)}>
                  {words.removeQuestion}
                </TextButton>
              </li>
            );
          })}
        </ol>
      ) : null}
      {written.length < MAX_WRITTEN ? (
        <Button variant="plain" size="sm" className="-ml-3 self-start" onClick={onAdd}>
          {words.addQuestion}
        </Button>
      ) : null}
    </div>
  );
}
