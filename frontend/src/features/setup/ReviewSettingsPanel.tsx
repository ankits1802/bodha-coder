"use client";

import { useState } from "react";
import { Button } from "@/components/ui/Button";
import { Field } from "@/components/ui/Field";
import { InlineAlert } from "@/components/ui/InlineAlert";
import { Input } from "@/components/ui/Input";
import { Panel, PanelHeader } from "@/components/ui/Panel";
import { Toggle } from "@/components/ui/Toggle";
import { useAction } from "@/hooks/useAction";
import { saveReviewSettings } from "@/lib/api/practice";
import type { ReviewSettings } from "@/lib/api/types";
import { PERCENT_FIELDS, SWITCH_FIELDS, percentDraft, settingsFrom, type PercentDraft, type PercentField } from "./reviewSettingsForm";
import { SETUP_TEXT } from "./strings";

const WORDS = SETUP_TEXT.review;

interface ReviewSettingsPanelProps {
  settings: ReviewSettings;
  onSaved: () => void;
}

export function ReviewSettingsPanel({ settings, onSaved }: ReviewSettingsPanelProps) {
  const [draft, setDraft] = useState<PercentDraft>(() => percentDraft(settings));
  const [saved, setSaved] = useState(false);
  const [left, setLeft] = useState<ReadonlySet<PercentField>>(new Set());
  const save = useAction(saveReviewSettings);
  const checked = settingsFrom(draft);
  const errorFor = (field: PercentField) => (draft[field].trim() !== "" || left.has(field) ? (checked.errors[field] ?? null) : null);
  const dirty = checked.settings !== null && JSON.stringify(checked.settings) !== JSON.stringify(percentSettings(settings));

  function change(next: PercentDraft): void {
    setSaved(false);
    setDraft(next);
  }

  async function submit(): Promise<void> {
    if (!checked.settings) return;
    const outcome = await save.run(checked.settings);
    if (!outcome.ok) return;
    setDraft(percentDraft(outcome.value));
    setSaved(true);
    onSaved();
  }

  return (
    <Panel aria-label={WORDS.title}>
      <PanelHeader title={WORDS.title} />
      {SWITCH_FIELDS.map((field) => (
        <div key={field} className="flex min-h-12 items-center justify-between gap-3 border-t border-hairline px-4 text-body">
          <span>{WORDS.switches[field]}</span>
          <Toggle label={WORDS.switches[field]} checked={draft[field]} onChange={(on) => change({ ...draft, [field]: on })} />
        </div>
      ))}
      <div className="grid gap-4 border-t border-hairline px-4 py-4 sm:grid-cols-3">
        {PERCENT_FIELDS.map((field) => (
          <Field key={field} label={WORDS.percents[field]} error={errorFor(field)}>
            {(control) => (
              <Input
                {...control}
                inputMode="numeric"
                value={draft[field]}
                onChange={(event) => change({ ...draft, [field]: event.target.value })}
                onBlur={() => setLeft((fields) => new Set(fields).add(field))}
                className="tabular-nums"
              />
            )}
          </Field>
        ))}
      </div>
      <div className="flex flex-wrap items-center justify-end gap-3 border-t border-hairline px-4 py-3">
        {save.error ? <InlineAlert tone="bad">{save.error}</InlineAlert> : null}
        {saved && !dirty ? (
          <span role="status" className="text-subhead text-secondary">
            {WORDS.saved}
          </span>
        ) : null}
        <Button pending={save.pending} disabled={!dirty} onClick={() => void submit()}>
          {WORDS.save}
        </Button>
      </div>
    </Panel>
  );
}

function percentSettings(settings: ReviewSettings): ReviewSettings {
  return settingsFrom(percentDraft(settings)).settings ?? settings;
}
