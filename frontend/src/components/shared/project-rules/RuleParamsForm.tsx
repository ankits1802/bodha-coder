"use client";

import { useState } from "react";
import { Button } from "@/components/ui/Button";
import { Field } from "@/components/ui/Field";
import { Input, NumberInput } from "@/components/ui/Input";
import { Select } from "@/components/ui/Select";
import type { ExamSystem, ProjectRule, RequiredElementKey, RuleParams } from "@/lib/api/types";
import { parseCodeList } from "@/lib/validation";
import { RULE_TEXT } from "./strings";

const words = RULE_TEXT;
const SYSTEMS = Object.keys(words.systems) as ExamSystem[];
const ELEMENT_OPTIONS = (Object.keys(words.elements) as RequiredElementKey[]).map((key) => ({ value: key, label: words.elements[key] }));

interface RuleParamsFormProps {
  rule: ProjectRule;
  pending: boolean;
  blocked: boolean;
  onSave: (params: RuleParams) => void;
  onCancel: () => void;
}

function SystemChoices({ chosen, onChange }: { chosen: ExamSystem[]; onChange: (systems: ExamSystem[]) => void }) {
  return (
    <fieldset className="m-0 flex flex-col gap-1.5 border-0 p-0">
      <legend className="mb-1.5 text-subhead font-medium">{words.fields.systems}</legend>
      <div className="grid gap-1.5 sm:grid-cols-2">
        {SYSTEMS.map((system) => (
          <label key={system} className="flex items-center gap-2 text-body">
            <input
              type="checkbox"
              checked={chosen.includes(system)}
              onChange={(event) => onChange(event.target.checked ? [...chosen, system] : chosen.filter((other) => other !== system))}
            />
            {words.systems[system]}
          </label>
        ))}
      </div>
    </fieldset>
  );
}

interface FieldsProps {
  rule: ProjectRule;
  params: RuleParams;
  codes: string;
  onChange: (params: RuleParams) => void;
  onCodes: (codes: string) => void;
}

function Fields({ rule, params, codes, onChange, onCodes }: FieldsProps) {
  if (rule.kind === "exam_systems_below") {
    return (
      <Field label={words.fields.count}>
        {(control) => <NumberInput {...control} value={params.count ?? ""} onChange={(event) => onChange({ count: Number(event.target.value) || null })} />}
      </Field>
    );
  }
  if (rule.kind === "exam_vitals_only") return <SystemChoices chosen={params.systems ?? []} onChange={(systems) => onChange({ systems })} />;
  if (rule.kind === "billed_code_in") {
    return (
      <Field label={words.fields.codes}>
        {(control) => <Input {...control} value={codes} onChange={(event) => onCodes(event.target.value)} />}
      </Field>
    );
  }
  return (
    <Field label={words.fields.element}>
      {(control) => <Select {...control} value={params.element ?? "signature"} options={ELEMENT_OPTIONS} onChange={(element) => onChange({ element })} />}
    </Field>
  );
}

export function RuleParamsForm({ rule, pending, blocked, onSave, onCancel }: RuleParamsFormProps) {
  const [params, setParams] = useState<RuleParams>(rule.params);
  const [codes, setCodes] = useState((rule.params.codes ?? []).join(", "));
  const chosen = rule.kind === "billed_code_in" ? { codes: parseCodeList(codes).codes } : params;
  return (
    <div className="flex flex-col gap-3 pt-3">
      <Fields rule={rule} params={params} codes={codes} onChange={setParams} onCodes={setCodes} />
      <div className="flex gap-2">
        <Button size="sm" pending={pending} disabled={blocked} onClick={() => onSave(chosen)}>
          {words.save}
        </Button>
        <Button size="sm" variant="plain" onClick={onCancel}>
          {words.cancel}
        </Button>
      </div>
    </div>
  );
}
