"use client";

import { useState, type FormEvent } from "react";
import { Button } from "@/components/ui/Button";
import { Dialog } from "@/components/ui/Dialog";
import { Field } from "@/components/ui/Field";
import { InlineAlert } from "@/components/ui/InlineAlert";
import { Input } from "@/components/ui/Input";
import { Select } from "@/components/ui/Select";
import { useAction } from "@/hooks/useAction";
import { addFacility, changeFacility } from "@/lib/api/facilities";
import type { Facility, FacilityInput, Place } from "@/lib/api/types";
import { facilityDraftFrom, facilityInputFrom, validateFacility, type FacilityDraft, type FacilityErrors } from "./facilityForm";
import { FACILITY_TEXT } from "./strings";

const FORM_ID = "facility-form";

interface FacilityDialogProps {
  facility: Facility | null;
  places: Place[];
  onClose: () => void;
  onSaved: () => void;
}

interface FacilityInputFieldProps {
  field: Exclude<keyof FacilityDraft, "place_code">;
  maxLength: number;
  optional?: boolean;
  className?: string;
}

function saveFacility(facility: Facility | null, input: FacilityInput): Promise<unknown> {
  return facility ? changeFacility(facility.id, input) : addFacility(input);
}

export function FacilityDialog({ facility, places, onClose, onSaved }: FacilityDialogProps) {
  const [draft, setDraft] = useState<FacilityDraft>(() => facilityDraftFrom(facility));
  const [errors, setErrors] = useState<FacilityErrors>({});
  const save = useAction(saveFacility);
  const words = FACILITY_TEXT.dialog;

  async function submit(event: FormEvent<HTMLFormElement>): Promise<void> {
    event.preventDefault();
    const found = validateFacility(draft);
    setErrors(found);
    if (Object.keys(found).length > 0) return;
    const outcome = await save.run(facility, facilityInputFrom(draft));
    if (outcome.ok) onSaved();
  }

  function text({ field, maxLength, optional = false, className }: FacilityInputFieldProps) {
    return (
      <Field label={words.fields[field]} error={errors[field]} optional={optional ? words.optional : undefined} className={className}>
        {(control) => (
          <Input {...control} maxLength={maxLength} autoComplete="off" value={draft[field]} onChange={(event) => setDraft({ ...draft, [field]: event.target.value })} />
        )}
      </Field>
    );
  }

  return (
    <Dialog
      open
      onClose={onClose}
      title={facility ? words.editTitle : words.addTitle}
      footer={
        <>
          <Button onClick={onClose}>{words.cancel}</Button>
          <Button type="submit" form={FORM_ID} variant="primary" pending={save.pending}>
            {words.save}
          </Button>
        </>
      }
    >
      <form id={FORM_ID} noValidate onSubmit={submit} className="grid gap-4 sm:grid-cols-2">
        {text({ field: "name", maxLength: 60, className: "sm:col-span-2" })}
        <Field label={words.place} error={errors.place_code}>
          {(control) => (
            <Select
              {...control}
              value={draft.place_code}
              options={[{ value: "", label: words.notChosen }, ...places.map((place) => ({ value: place.code, label: FACILITY_TEXT.kind(place.name, place.code) }))]}
              onChange={(place_code) => setDraft({ ...draft, place_code })}
            />
          )}
        </Field>
        {text({ field: "npi", maxLength: 10, optional: true })}
        {text({ field: "street", maxLength: 55, className: "sm:col-span-2" })}
        {text({ field: "street_2", maxLength: 55, optional: true, className: "sm:col-span-2" })}
        {text({ field: "city", maxLength: 30 })}
        <div className="grid grid-cols-2 gap-4">
          {text({ field: "state", maxLength: 2 })}
          {text({ field: "zip_code", maxLength: 10 })}
        </div>
        {save.error ? (
          <div className="sm:col-span-2">
            <InlineAlert tone="bad">{save.error}</InlineAlert>
          </div>
        ) : null}
      </form>
    </Dialog>
  );
}
