"use client";

import { useState } from "react";
import { REQUEST_LIMIT } from "@/components/shared/project-rules/RuleAsk";
import { RULE_TEXT } from "@/components/shared/project-rules/strings";
import { Button } from "@/components/ui/Button";
import { Field } from "@/components/ui/Field";
import { InlineAlert } from "@/components/ui/InlineAlert";
import { TextArea } from "@/components/ui/Input";
import { useAction } from "@/hooks/useAction";
import { draftSpecialtyRules } from "@/lib/api/specialtyLists";
import type { SpecialtyDraft, UnmappedPart } from "@/lib/api/types";
import { SPECIALTY_TEXT } from "./strings";
import { useUnfinished, type MarkUnfinished } from "./useUnfinished";

const words = SPECIALTY_TEXT.rules;

interface NewRuleProps {
  onDrafted: (rules: SpecialtyDraft["rules"]) => void;
  onUnfinished: MarkUnfinished;
}

export function NewRule({ onDrafted, onUnfinished }: NewRuleProps) {
  const [text, setText] = useState("");
  const [unmapped, setUnmapped] = useState<UnmappedPart[]>([]);
  const draft = useAction(draftSpecialtyRules);
  useUnfinished(onUnfinished, "new-rule", draft.pending || text.trim() !== "");

  async function add(): Promise<void> {
    const outcome = await draft.run(text.trim());
    if (!outcome.ok) return;
    onDrafted(outcome.value.rules);
    setUnmapped(outcome.value.unmapped);
    setText("");
  }

  return (
    <div className="flex flex-col items-start gap-3 border-t border-hairline px-inset py-4">
      <Field label={words.ask} className="w-full">
        {(control) => <TextArea {...control} rows={2} maxLength={REQUEST_LIMIT} value={text} onChange={(event) => setText(event.target.value)} />}
      </Field>
      <Button pending={draft.pending} disabled={!text.trim()} onClick={() => void add()}>
        {words.turn}
      </Button>
      {draft.error ? <InlineAlert tone="bad">{draft.error}</InlineAlert> : null}
      {unmapped.map((part) => (
        <InlineAlert key={part.text} tone="warn">
          {RULE_TEXT.unmapped(part.text, RULE_TEXT.reasons[part.reason])}
        </InlineAlert>
      ))}
    </div>
  );
}
