"use client";

import { Button } from "@/components/ui/Button";
import { Field } from "@/components/ui/Field";
import { InlineAlert } from "@/components/ui/InlineAlert";
import { TextArea } from "@/components/ui/Input";
import { Panel } from "@/components/ui/Panel";
import { RULE_TEXT } from "./strings";
import { useDictation } from "./useDictation";

const words = RULE_TEXT;
export const REQUEST_LIMIT = 2000;

interface RuleAskProps {
  text: string;
  pending: boolean;
  busy: boolean;
  onText: (text: string) => void;
  onHeard: (words: string) => void;
  onDraft: () => void;
}

function MicGlyph() {
  return (
    <svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="1.4">
      <rect x="5.5" y="1.5" width="5" height="8.5" rx="2.5" />
      <path d="M3 7.5a5 5 0 0 0 10 0M8 12.5v2" />
    </svg>
  );
}

export function RuleAsk({ text, pending, busy, onText, onHeard, onDraft }: RuleAskProps) {
  const dictation = useDictation(onHeard);
  const tooLong = text.length > REQUEST_LIMIT;

  return (
    <Panel inset="card" className="flex flex-col gap-3">
      <Field label={words.ask} error={tooLong ? words.tooLong(REQUEST_LIMIT) : null}>
        {(control) => <TextArea {...control} rows={3} value={text} onChange={(event) => onText(event.target.value)} />}
      </Field>
      <div className="flex flex-wrap items-center gap-2">
        <Button pending={pending} disabled={!text.trim() || tooLong || (busy && !pending)} onClick={onDraft}>
          {words.turn}
        </Button>
        {dictation.supported ? (
          <Button variant="plain" aria-pressed={dictation.listening} onClick={dictation.toggle}>
            <MicGlyph />
            {dictation.listening ? words.stopDictating : words.dictate}
          </Button>
        ) : null}
      </div>
      {dictation.problem ? <InlineAlert tone="warn">{words.dictation[dictation.problem]}</InlineAlert> : null}
    </Panel>
  );
}
