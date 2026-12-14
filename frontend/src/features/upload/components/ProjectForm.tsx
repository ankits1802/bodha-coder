"use client";

import type { ReactNode } from "react";
import { SHARED_TEXT } from "@/components/shared/strings";
import { DateRange } from "@/components/ui/DateRange";
import { Field } from "@/components/ui/Field";
import { Input } from "@/components/ui/Input";
import { Panel } from "@/components/ui/Panel";
import { Select } from "@/components/ui/Select";
import { StatusDot } from "@/components/ui/StatusDot";
import type { Provider } from "@/lib/api/types";
import { EVERY_VISIT, FOCUS_CODE, OTHER_CODES, type CodeChoice, type DraftProblem, type ProjectDraft } from "../projectDraft";
import { PROJECT_UPLOAD_TEXT } from "../projectStrings";
import { UPLOAD_TEXT } from "../strings";

const words = PROJECT_UPLOAD_TEXT.form;
const CODE_OPTIONS: { value: CodeChoice; label: string }[] = [
  { value: EVERY_VISIT, label: words.everyVisit },
  { value: FOCUS_CODE, label: words.onlyCode(FOCUS_CODE) },
  { value: OTHER_CODES, label: words.otherCodes },
];

interface ProjectFormProps {
  draft: ProjectDraft;
  providers: Provider[];
  problems: readonly DraftProblem[];
  today: string;
  locked: boolean;
  onChange: (draft: ProjectDraft) => void;
  rules?: ReactNode;
}

function shownError(problems: readonly DraftProblem[], problem: DraftProblem, text: string): string | null {
  return problems.includes(problem) ? text : null;
}

export function ProjectForm({ draft, providers, problems, today, locked, onChange, rules }: ProjectFormProps) {
  const providerOptions = providers.map((provider) => ({ value: provider.id, label: UPLOAD_TEXT.plan.providerOption(provider.name, provider.credential) }));
  return (
    <Panel aria-label={words.label} className="flex flex-col gap-4 p-5">
      <fieldset disabled={locked} className="m-0 flex min-w-0 flex-col gap-4 border-0 p-0">
        <Field label={words.name} error={shownError(problems, "name", words.nameMissing)}>
          {(control) => <Input {...control} value={draft.name} maxLength={120} onChange={(event) => onChange({ ...draft, name: event.target.value })} />}
        </Field>
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label={words.provider}>
            {(control) => (
              <Select {...control} value={draft.providerId} options={providerOptions} onChange={(providerId) => onChange({ ...draft, providerId })} />
            )}
          </Field>
          <Field label={words.codes}>
            {(control) => <Select {...control} value={draft.codes} options={CODE_OPTIONS} onChange={(codes) => onChange({ ...draft, codes })} />}
          </Field>
        </div>
        {draft.codes === OTHER_CODES ? (
          <Field label={words.codeList} error={shownError(problems, "codes", words.codesMissing)}>
            {(control) => <Input {...control} value={draft.otherCodes} onChange={(event) => onChange({ ...draft, otherCodes: event.target.value })} />}
          </Field>
        ) : null}
        <div className="grid gap-4 sm:grid-cols-2">
          <DateRange
            start={draft.start}
            end={draft.end}
            max={today}
            today={today}
            labels={{ start: words.from, end: words.to }}
            onChange={(range) => onChange({ ...draft, start: range.start, end: range.end })}
          />
        </div>
        {problems.includes("dates") ? <span className="text-footnote text-bad-text">{words.datesMissing}</span> : null}
      </fieldset>
      <dl className="m-0 flex flex-col gap-1.5">
        <dt className="text-subhead font-medium text-label">{words.contact}</dt>
        <dd className="m-0 rounded-field bg-page px-4 py-3">
          <StatusDot tone="neutral">{SHARED_TEXT.audit.notContacted}</StatusDot>
        </dd>
      </dl>
      {rules}
    </Panel>
  );
}
