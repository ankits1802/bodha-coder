"use client";

import { useState } from "react";
import { Button } from "@/components/ui/Button";
import { Field } from "@/components/ui/Field";
import { TextArea } from "@/components/ui/Input";
import { Panel } from "@/components/ui/Panel";
import { RULE_TEXT } from "./strings";
import { useDictation } from "./useDictation";

const words = RULE_TEXT;
const REQUEST_LIMIT = 2000;

interface RuleAskProps {
  pending: boolean;
  onDraft: (text: string) => Promise<boolean>;
}

function MicGlyph() {
  return (
    <svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="1.4">
      <rect x="5.5" y="1.5" width="5" height="8.5" rx="2.5" />
      <path d="M3 7.5a5 5 0 0 0 10 0M8 12.5v2" />
    </svg>
  );
}

export function RuleAsk({ pending, onDraft }: RuleAskProps) {
  const [text, setText] = useState("");
  const dictation = useDictation((heard) => setText((current) => (current.trim() ? `${current.trim()} ${heard}` : heard).slice(0, REQUEST_LIMIT)));

  async function turn(): Promise<void> {
    if (!text.trim()) return;
    if (await onDraft(text.trim())) setText("");
  }

  return (
    <Panel inset="card" className="flex flex-col gap-3">
      <Field label={words.ask}>
        {(control) => <TextArea {...control} rows={3} maxLength={REQUEST_LIMIT} value={text} onChange={(event) => setText(event.target.value)} />}
      </Field>
      <div className="flex flex-wrap items-center gap-2">
        <Button pending={pending} disabled={!text.trim()} onClick={() => void turn()}>
          {words.turn}
        </Button>
        {dictation.supported ? (
          <Button variant="plain" aria-pressed={dictation.listening} onClick={dictation.toggle}>
            <MicGlyph />
            {dictation.listening ? words.stopDictating : words.dictate}
          </Button>
        ) : null}
      </div>
    </Panel>
  );
}
