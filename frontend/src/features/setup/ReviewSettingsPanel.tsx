"use client";

import { useState } from "react";
import { useLeaveGuard } from "@/components/shared/leave-guard/useLeaveGuard";
import { Button } from "@/components/ui/Button";
import { InlineAlert } from "@/components/ui/InlineAlert";
import { Panel, PanelHeader } from "@/components/ui/Panel";
import { Toggle } from "@/components/ui/Toggle";
import { useAction } from "@/hooks/useAction";
import { saveReviewSettings } from "@/lib/api/practice";
import type { CoderOption, ReviewSettings } from "@/lib/api/types";
import { AutoAssignRows } from "./AutoAssignRows";
import { PercentRow } from "./PercentRow";
import {
  PERCENT_FIELDS,
  SWITCH_FIELDS,
  chooseSample,
  percentDraft,
  sampleChoice,
  settingsFrom,
  type PercentDraft,
  type PercentField,
} from "./reviewSettingsForm";
import { SETUP_TEXT } from "./strings";

const WORDS = SETUP_TEXT.review;

interface ReviewSettingsPanelProps {
  settings: ReviewSettings;
  coders: readonly CoderOption[];
  onSaved: () => void;
}

export function ReviewSettingsPanel({ settings, coders, onSaved }: ReviewSettingsPanelProps) {
  const [draft, setDraft] = useState<PercentDraft>(() => percentDraft(settings, coders));
  const [saved, setSaved] = useState(false);
  const [left, setLeft] = useState<ReadonlySet<PercentField>>(new Set());
  const save = useAction(saveReviewSettings);
  const checked = settingsFrom(draft);
  const errorFor = (field: PercentField) => (draft[field].trim() !== "" || left.has(field) ? (checked.errors[field] ?? null) : null);
  const dirty = checked.settings !== null && JSON.stringify(checked.settings) !== JSON.stringify(percentSettings(settings));
  useLeaveGuard(dirty ? SETUP_TEXT.leave : null);

  function change(next: PercentDraft): void {
    setSaved(false);
    setDraft(next);
  }

  async function submit(): Promise<void> {
    if (!checked.settings) return;
    const outcome = await save.run(checked.settings);
    if (!outcome.ok) return;
    setDraft(percentDraft(outcome.value, coders));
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
      {PERCENT_FIELDS.map((field) => (
        <PercentRow
          key={field}
          label={WORDS.labels[field]}
          fieldLabel={WORDS.percents[field]}
          value={draft[field]}
          error={errorFor(field)}
          presets={
            field === "sample_pass_percent"
              ? undefined
              : { choice: sampleChoice(draft, field), onChoose: (choice) => change(chooseSample(draft, field, choice)) }
          }
          onChange={(text) => change({ ...draft, [field]: text })}
          onLeave={() => setLeft((fields) => new Set(fields).add(field))}
        />
      ))}
      <AutoAssignRows
        on={draft.auto_assign}
        chosen={draft.auto_assign_coders}
        coders={coders}
        onSwitch={(on) => change({ ...draft, auto_assign: on })}
        onChange={(chosen) => change({ ...draft, auto_assign_coders: chosen })}
      />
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
