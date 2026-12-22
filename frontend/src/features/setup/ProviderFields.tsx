import { Field } from "@/components/ui/Field";
import { Select } from "@/components/ui/Select";
import { Toggle } from "@/components/ui/Toggle";
import type { PayerOption, Place } from "@/lib/api/types";
import { ProviderTextInput, type ProviderInputHandlers } from "./ProviderTextInput";
import { SpecialtyField } from "./SpecialtyField";
import { CREDENTIALS, PROVIDER_TEXT } from "./strings";

interface ProviderFieldsProps extends ProviderInputHandlers {
  places: Place[];
  payers: PayerOption[];
  onActive: (active: boolean) => void;
}

export function ProviderFields({ places, payers, onActive, ...handlers }: ProviderFieldsProps) {
  const words = PROVIDER_TEXT.dialog;
  const { draft, onChange } = handlers;
  return (
    <div className="grid gap-4 sm:grid-cols-2">
      <ProviderTextInput {...handlers} field="name" label={words.name} optional={false} />
      <Field label={words.credential}>
        {(control) => (
          <Select
            {...control}
            value={draft.credential}
            options={CREDENTIALS.map((credential) => ({ value: credential, label: credential }))}
            onChange={(value) => onChange("credential", value)}
          />
        )}
      </Field>
      <SpecialtyField value={draft.specialty} onChange={(value) => onChange("specialty", value)} />
      <ProviderTextInput {...handlers} field="npi" label={words.npi} optional />
      <Field label={words.place} optional={words.optional}>
        {(control) => (
          <Select
            {...control}
            value={draft.place_code}
            options={[{ value: "", label: words.noPlace }, ...places.map((place) => ({ value: place.code, label: `${place.name} (${place.code})` }))]}
            onChange={(value) => onChange("place_code", value)}
          />
        )}
      </Field>
      {payers.length > 0 ? <UsualPayer payers={payers} value={draft.payer} onChange={(value) => onChange("payer", value)} /> : null}
      <ProviderTextInput {...handlers} field="email" label={words.email} type="email" optional={draft.channel !== "email"} />
      <div className="flex items-center justify-between gap-3 sm:col-span-2">
        <span aria-hidden="true" className="text-subhead font-medium">
          {words.active}
        </span>
        <Toggle label={words.active} checked={draft.active} onChange={onActive} />
      </div>
    </div>
  );
}

function UsualPayer({ payers, value, onChange }: { payers: PayerOption[]; value: string; onChange: (value: string) => void }) {
  const words = PROVIDER_TEXT.dialog;
  return (
    <Field label={words.payer} optional={words.optional}>
      {(control) => (
        <Select
          {...control}
          value={value}
          options={[{ value: "", label: words.noPayer }, ...payers.map((payer) => ({ value: payer.id, label: payer.name }))]}
          onChange={onChange}
        />
      )}
    </Field>
  );
}
