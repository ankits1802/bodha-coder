"use client";

import { useState } from "react";
import { useLeaveGuard } from "@/components/shared/leave-guard/useLeaveGuard";
import { Button } from "@/components/ui/Button";
import { Field } from "@/components/ui/Field";
import { InlineAlert } from "@/components/ui/InlineAlert";
import { TextArea } from "@/components/ui/Input";
import { Toggle } from "@/components/ui/Toggle";
import { useAction } from "@/hooks/useAction";
import { saveRepeatVisits } from "@/lib/api/practice";
import type { RepeatVisits } from "@/lib/api/types";
import { formatCount } from "@/lib/format";
import {
  MAX_WINDOWS,
  draftFrom,
  isChanged,
  settingsFrom,
  specialtyError,
  windowErrors,
  withNewWindow,
  type RepeatDraft,
  type WindowDraft,
  type WindowField,
} from "./repeatVisitDraft";
import { RepeatWindowRow } from "./RepeatWindowRow";
import { SETUP_TEXT } from "./strings";

const WORDS = SETUP_TEXT.repeatVisits;
const ROW = "border-t border-hairline px-4 py-3";

interface RepeatVisitsFormProps {
  stored: RepeatVisits;
  onSaved: (settings: RepeatVisits) => void;
}

const fieldKey = (row: WindowDraft, field: WindowField) => `${row.id}:${field}`;

export function RepeatVisitsForm({ stored, onSaved }: RepeatVisitsFormProps) {
  const [draft, setDraft] = useState<RepeatDraft>(() => draftFrom(stored));
  const [left, setLeft] = useState<ReadonlySet<string>>(() => new Set());
  const [saved, setSaved] = useState(false);
  const save = useAction(saveRepeatVisits);
  const errors = windowErrors(draft.windows);
  const settings = settingsFrom(draft);
  const changed = isChanged(draft, stored);
  useLeaveGuard(changed ? SETUP_TEXT.leave : null);

  function change(next: RepeatDraft): void {
    setSaved(false);
    setDraft(next);
  }

  function shownErrors(row: WindowDraft) {
    const found = errors.get(row.id) ?? {};
    const shows = (field: WindowField) => row[field].trim() !== "" || left.has(fieldKey(row, field));
    return { visits: shows("visits") ? found.visits : undefined, days: shows("days") ? found.days : undefined };
  }

  async function submit(): Promise<void> {
    if (settings === null) return;
    const outcome = await save.run(settings);
    if (!outcome.ok) return;
    setDraft(draftFrom(outcome.value));
    setLeft(new Set());
    setSaved(true);
    onSaved(outcome.value);
  }

  return (
    <>
      {draft.windows.length > 0 ? (
        <ul aria-label={WORDS.windowsLabel} className="m-0 list-none p-0">
          {draft.windows.map((row, index) => (
            <RepeatWindowRow
              key={row.id}
              row={row}
              number={index + 1}
              errors={shownErrors(row)}
              onChange={(next) => change({ ...draft, windows: draft.windows.map((item) => (item.id === next.id ? next : item)) })}
              onLeave={(field) => setLeft((current) => new Set(current).add(fieldKey(row, field)))}
              onRemove={() => change({ ...draft, windows: draft.windows.filter((item) => item.id !== row.id) })}
            />
          ))}
        </ul>
      ) : (
        <p className={`m-0 text-secondary ${ROW}`}>{WORDS.none}</p>
      )}
      <div className={ROW}>
        <Button size="sm" disabled={draft.windows.length >= MAX_WINDOWS} onClick={() => change({ ...draft, windows: withNewWindow(draft.windows) })}>
          {WORDS.add}
        </Button>
      </div>
      <Field label={WORDS.specialties} error={specialtyError(draft.specialties)} className={ROW}>
        {(control) => (
          <TextArea
            {...control}
            rows={3}
            autoComplete="off"
            placeholder={WORDS.specialtiesExample}
            value={draft.specialties}
            onChange={(event) => change({ ...draft, specialties: event.target.value })}
          />
        )}
      </Field>
      <div className={`flex items-center justify-between gap-4 ${ROW}`}>
        <span aria-hidden="true" className="text-body">
          {WORDS.facilityRounds}
        </span>
        <Toggle label={WORDS.facilityRounds} checked={draft.facilityRounds} onChange={(facilityRounds) => change({ ...draft, facilityRounds })} />
      </div>
      <div className={`flex items-center justify-between gap-4 ${ROW}`}>
        <span className="text-body">{WORDS.copiedTextWindow}</span>
        <span className="text-secondary tabular-nums">{WORDS.windowDays(formatCount(stored.copied_text_days))}</span>
      </div>
      <div className="flex flex-wrap items-center justify-end gap-3 border-t border-hairline px-4 py-3">
        {save.error ? <InlineAlert tone="bad">{save.error}</InlineAlert> : null}
        {saved && !changed ? (
          <span role="status" className="text-subhead text-secondary">
            {WORDS.saved}
          </span>
        ) : null}
        <Button pending={save.pending} disabled={!changed || settings === null} onClick={() => void submit()}>
          {WORDS.save}
        </Button>
      </div>
    </>
  );
}
