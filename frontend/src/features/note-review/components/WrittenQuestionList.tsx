import { useEffect, useId, useRef } from "react";
import { Button } from "@/components/ui/Button";
import { TextArea } from "@/components/ui/Input";
import { Select, type SelectOption } from "@/components/ui/Select";
import { TextButton } from "@/components/ui/TextButton";
import { MAX_WRITTEN, type WrittenDraft } from "../askRequest";
import { REVIEW_TEXT } from "../strings";

const QUOTE_LABEL_LENGTH = 70;

interface WrittenQuestionListProps {
  written: WrittenDraft[];
  quotes: string[];
  offset: number;
  showErrors: boolean;
  onChange: (written: WrittenDraft[]) => void;
  onAdd: () => void;
}

function quoteOptions(quotes: string[]): SelectOption[] {
  const shortened = (quote: string) => (quote.length > QUOTE_LABEL_LENGTH ? `${quote.slice(0, QUOTE_LABEL_LENGTH)}…` : quote);
  return [{ value: "", label: REVIEW_TEXT.askDialog.noQuote }, ...quotes.map((quote) => ({ value: quote, label: shortened(quote) }))];
}

export function WrittenQuestionList({ written, quotes, offset, showErrors, onChange, onAdd }: WrittenQuestionListProps) {
  const words = REVIEW_TEXT.askDialog;
  const edit = (id: string, change: Partial<WrittenDraft>) => onChange(written.map((draft) => (draft.id === id ? { ...draft, ...change } : draft)));
  const remove = (id: string) => onChange(written.filter((draft) => draft.id !== id));
  const last = useRef<HTMLTextAreaElement>(null);
  const shown = useRef(written.length);
  const detailId = useId();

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
            const describedBy = draft.detail ? `${detailId}-${draft.id}` : undefined;
            return (
              <li key={draft.id} className="flex flex-col gap-2 border-t border-hairline px-4 py-3.5 first:border-t-0">
                <TextArea
                  aria-label={words.wording(offset + index + 1)}
                  aria-describedby={describedBy}
                  aria-invalid={showErrors && empty ? true : undefined}
                  value={draft.text}
                  ref={index === written.length - 1 ? last : undefined}
                  onChange={(event) => edit(draft.id, { text: event.target.value })}
                  rows={2}
                />
                {describedBy ? (
                  <p id={describedBy} className="m-0 px-1 text-subhead text-secondary">
                    {draft.detail}
                  </p>
                ) : null}
                {quotes.length > 0 ? (
                  <Select
                    label={words.quote(offset + index + 1)}
                    value={draft.quote ?? ""}
                    options={quoteOptions(quotes)}
                    onChange={(quote) => edit(draft.id, { quote: quote || null })}
                  />
                ) : null}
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
