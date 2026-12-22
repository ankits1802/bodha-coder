import { CodeChip } from "@/components/ui/CodeChip";
import { Field } from "@/components/ui/Field";
import { Select } from "@/components/ui/Select";
import type { ClaimDrug, DrugUnit } from "@/lib/api/types";
import { DRUG_UNITS, type DrugErrors } from "../claimVisitModel";
import { CLAIM_DETAILS_TEXT } from "../strings";
import { DetailInput } from "./DetailInput";

interface DrugFieldsProps {
  drug: ClaimDrug;
  units: number;
  errors: DrugErrors;
  onChange: (drug: ClaimDrug) => void;
}

export function DrugFields({ drug, units, errors, onChange }: DrugFieldsProps) {
  const words = CLAIM_DETAILS_TEXT;
  return (
    <div role="group" aria-label={drug.code} className="flex flex-col gap-3 border-t border-hairline pt-3.5">
      <div className="flex items-center gap-2 text-body">
        <CodeChip code={drug.code} />
        <span>{words.units(units)}</span>
      </div>
      <div className="grid gap-4 sm:grid-cols-3">
        <DetailInput label={words.ndc} value={drug.ndc} maxLength={13} error={errors.ndc} onChange={(ndc) => onChange({ ...drug, ndc })} />
        <DetailInput
          label={words.quantity}
          value={drug.quantity}
          maxLength={11}
          error={errors.quantity}
          onChange={(quantity) => onChange({ ...drug, quantity })}
        />
        <Field label={words.unit}>
          {(control) => (
            <Select<DrugUnit>
              {...control}
              value={drug.unit}
              options={DRUG_UNITS.map((unit) => ({ value: unit, label: words.drugUnits[unit] }))}
              onChange={(unit) => onChange({ ...drug, unit })}
            />
          )}
        </Field>
      </div>
    </div>
  );
}
