import { DatePicker } from "@/components/ui/DatePicker";
import { Field } from "@/components/ui/Field";
import { Select } from "@/components/ui/Select";
import type { ClaimVisitNeeds } from "@/lib/api/types";
import type { VisitChange, VisitDraft, VisitErrors } from "../claimVisitModel";
import { CLAIM_DETAILS_TEXT } from "../strings";
import { DetailInput } from "./DetailInput";

interface VisitFieldsProps {
  needs: ClaimVisitNeeds;
  draft: VisitDraft;
  errors: VisitErrors;
  serviceDate: string;
  onChange: VisitChange;
}

export function VisitFields({ needs, draft, errors, serviceDate, onChange }: VisitFieldsProps) {
  const words = CLAIM_DETAILS_TEXT;
  const facilities = needs.facilities.map((facility) => ({ value: facility.id, label: facility.name }));
  return (
    <div className="grid gap-4 sm:grid-cols-2">
      {needs.needs_facility ? (
        <Field label={words.facility} className="sm:col-span-2">
          {(control) => (
            <Select
              {...control}
              value={draft.facility_id}
              options={[{ value: "", label: words.notChosen }, ...facilities]}
              onChange={(facility_id) => onChange({ facility_id })}
            />
          )}
        </Field>
      ) : null}
      {needs.needs_admission ? (
        <Field label={words.admissionDate} className="sm:col-span-2">
          {(control) => (
            <DatePicker
              {...control}
              value={draft.admission_date}
              max={serviceDate}
              onChange={(admission_date) => onChange({ admission_date })}
              onUnread={() => onChange({ admission_date: null })}
            />
          )}
        </Field>
      ) : null}
      <DetailInput
        label={words.referringLast}
        value={draft.referring_last}
        maxLength={60}
        optional
        error={errors.referring_last}
        onChange={(referring_last) => onChange({ referring_last })}
      />
      <DetailInput
        label={words.referringFirst}
        value={draft.referring_first}
        maxLength={35}
        optional
        error={errors.referring_first}
        onChange={(referring_first) => onChange({ referring_first })}
      />
      <DetailInput
        label={words.referringNpi}
        value={draft.referring_npi}
        maxLength={10}
        optional
        error={errors.referring_npi}
        onChange={(referring_npi) => onChange({ referring_npi })}
      />
      {needs.has_lab ? (
        <DetailInput
          label={words.clia}
          value={draft.clia_number}
          maxLength={10}
          error={errors.clia_number}
          onChange={(clia_number) => onChange({ clia_number })}
        />
      ) : null}
    </div>
  );
}
