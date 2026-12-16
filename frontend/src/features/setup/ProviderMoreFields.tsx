import { Field } from "@/components/ui/Field";
import { Select } from "@/components/ui/Select";
import type { Channel } from "@/lib/api/types";
import { CHANNEL_LABELS } from "@/lib/labels";
import { ProviderTextInput, type ProviderInputHandlers } from "./ProviderTextInput";
import { PROVIDER_TEXT } from "./strings";

interface ProviderMoreFieldsProps extends ProviderInputHandlers {
  canSendTexts: boolean;
}

const CHANNELS: readonly Channel[] = ["email", "sms"];

export function ProviderMoreFields({ canSendTexts, ...handlers }: ProviderMoreFieldsProps) {
  const words = PROVIDER_TEXT.dialog;
  const { draft, onChange } = handlers;
  return (
    <div className="grid gap-4 sm:grid-cols-2">
      <ProviderTextInput {...handlers} field="last_name" label={words.lastName} optional />
      <ProviderTextInput {...handlers} field="first_name" label={words.firstName} optional />
      <ProviderTextInput {...handlers} field="name_suffix" label={words.nameSuffix} optional />
      <ProviderTextInput {...handlers} field="specialty" label={words.specialty} optional />
      {canSendTexts ? (
        <>
          <Field label={words.channel}>
            {(control) => (
              <Select
                {...control}
                value={draft.channel}
                options={CHANNELS.map((channel) => ({ value: channel, label: CHANNEL_LABELS[channel] }))}
                onChange={(value) => onChange("channel", value)}
              />
            )}
          </Field>
          <ProviderTextInput {...handlers} field="phone" label={words.phone} type="tel" optional={draft.channel !== "sms"} />
        </>
      ) : null}
    </div>
  );
}
