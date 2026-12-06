"use client";

import { useState, type FormEvent } from "react";
import { Button } from "@/components/ui/Button";
import { Dialog } from "@/components/ui/Dialog";
import { Field } from "@/components/ui/Field";
import { InlineAlert } from "@/components/ui/InlineAlert";
import { Input } from "@/components/ui/Input";
import { useAction } from "@/hooks/useAction";
import { setServiceTier } from "@/lib/api/hq";
import type { ServiceUsage, TierRates } from "@/lib/api/types";
import { ChoiceField } from "../practices/FormFields";
import { HQ_TEXT } from "../strings";
import { asksRate, rateIsOptional, tierDraft, tierInput, tierLabels, tierPlans, type TierDraft } from "./serviceTierForm";

const FORM_ID = "service-tier";

interface ServiceTierDialogProps {
  practiceId: string;
  practiceName: string;
  usage: ServiceUsage;
  rates: TierRates;
  onClose: () => void;
  onSaved: () => void;
}

export function ServiceTierDialog({ practiceId, practiceName, usage, rates, onClose, onSaved }: ServiceTierDialogProps) {
  const words = HQ_TEXT.practice.service;
  const [draft, setDraft] = useState<TierDraft>(() => tierDraft(usage));
  const [tried, setTried] = useState(false);
  const save = useAction(setServiceTier);
  const input = tierInput(draft);

  async function submit(event: FormEvent<HTMLFormElement>): Promise<void> {
    event.preventDefault();
    setTried(true);
    if (!input) return;
    if ((await save.run(practiceId, input)).ok) onSaved();
  }

  return (
    <Dialog
      open
      onClose={onClose}
      title={words.title(practiceName)}
      footer={
        <>
          <Button onClick={onClose}>{words.cancel}</Button>
          <Button type="submit" form={FORM_ID} variant="primary" pending={save.pending}>
            {words.save}
          </Button>
        </>
      }
    >
      <form id={FORM_ID} noValidate onSubmit={(event) => void submit(event)} className="flex flex-col gap-4">
        <ChoiceField label={words.tier} value={draft.plan} options={tierPlans(usage)} labels={tierLabels(rates)} onChange={(plan) => setDraft({ ...draft, plan })} />
        {asksRate(draft.plan) ? (
          <Field label={words.rate} optional={rateIsOptional(draft.plan) ? words.optional : undefined} error={tried && !input ? words.invalidRate : null}>
            {(control) => (
              <Input
                {...control}
                inputMode="numeric"
                value={draft.rate}
                placeholder={rateIsOptional(draft.plan) ? String(rates.coding) : undefined}
                onChange={(event) => setDraft({ ...draft, rate: event.target.value })}
              />
            )}
          </Field>
        ) : null}
        {save.error ? <InlineAlert tone="bad">{save.error}</InlineAlert> : null}
      </form>
    </Dialog>
  );
}
