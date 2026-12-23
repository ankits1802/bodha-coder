"use client";

import { useState } from "react";
import { Button } from "@/components/ui/Button";
import { Field } from "@/components/ui/Field";
import { TextArea } from "@/components/ui/Input";
import { Select } from "@/components/ui/Select";
import type { RequiredElementKey, RuleParams } from "@/lib/api/types";
import { RULE_QUESTION_MAX } from "@/lib/validation";
import { CodesInput } from "./CodesInput";
import { RULE_TEXT } from "./strings";
import { savedParams, type DescribedRule } from "./ruleWords";

const words = RULE_TEXT;
const ELEMENT_OPTIONS = (Object.keys(words.elements) as RequiredElementKey[]).map((key) => ({ value: key, label: words.elements[key] }));

interface RuleParamsFormProps {
  rule: DescribedRule;
  pending: boolean;
  blocked: boolean;
  onSave: (params: RuleParams) => void;
  onCancel: () => void;
}

interface FieldsProps {
  rule: DescribedRule;
  params: RuleParams;
  codes: string;
  onChange: (params: RuleParams) => void;
  onCodes: (codes: string) => void;
}

function CodesField({ codes, optional, onCodes }: { codes: string; optional: boolean; onCodes: (codes: string) => void }) {
  return (
    <Field label={words.fields.codes} optional={optional ? words.fields.optional : undefined}>
      {(control) => <CodesInput {...control} value={codes} onChange={onCodes} />}
    </Field>
  );
}

function Fields({ rule, params, codes, onChange, onCodes }: FieldsProps) {
  if (rule.kind === "custom") {
    return (
      <>
        <Field label={words.fields.question}>
          {(control) => <TextArea {...control} rows={2} maxLength={RULE_QUESTION_MAX} value={params.question ?? ""} onChange={(event) => onChange({ ...params, question: event.target.value })} />}
        </Field>
        <CodesField codes={codes} optional onCodes={onCodes} />
      </>
    );
  }
  if (rule.kind === "billed_code_in") return <CodesField codes={codes} optional={false} onCodes={onCodes} />;
  return (
    <Field label={words.fields.element}>
      {(control) => <Select {...control} value={params.element ?? "signature"} options={ELEMENT_OPTIONS} onChange={(element) => onChange({ element })} />}
    </Field>
  );
}

export function RuleParamsForm({ rule, pending, blocked, onSave, onCancel }: RuleParamsFormProps) {
  const [params, setParams] = useState<RuleParams>(rule.params);
  const [codes, setCodes] = useState((rule.params.codes ?? []).join(", "));
  return (
    <div className="flex flex-col gap-3 pt-3">
      <Fields rule={rule} params={params} codes={codes} onChange={setParams} onCodes={setCodes} />
      <div className="flex gap-2">
        <Button size="sm" pending={pending} disabled={blocked} onClick={() => onSave(savedParams(rule, params, codes))}>
          {words.save}
        </Button>
        <Button size="sm" variant="plain" onClick={onCancel}>
          {words.cancel}
        </Button>
      </div>
    </div>
  );
}
