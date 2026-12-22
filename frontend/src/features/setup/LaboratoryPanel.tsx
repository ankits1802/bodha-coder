"use client";

import { useState, type FormEvent } from "react";
import { showToast } from "@/components/shared/toast/toastStore";
import { Button } from "@/components/ui/Button";
import { Field } from "@/components/ui/Field";
import { InlineAlert } from "@/components/ui/InlineAlert";
import { Input } from "@/components/ui/Input";
import { Panel, PanelHeader } from "@/components/ui/Panel";
import { useAction } from "@/hooks/useAction";
import { saveClia } from "@/lib/api/facilities";
import { FACILITY_TEXT } from "./strings";

interface LaboratoryPanelProps {
  cliaNumber: string | null;
  onSaved: () => void;
}

export function LaboratoryPanel({ cliaNumber, onSaved }: LaboratoryPanelProps) {
  const [value, setValue] = useState(cliaNumber ?? "");
  const save = useAction(saveClia);
  const words = FACILITY_TEXT.laboratory;

  async function submit(event: FormEvent<HTMLFormElement>): Promise<void> {
    event.preventDefault();
    const outcome = await save.run(value.trim() || null);
    if (!outcome.ok) return;
    showToast(words.saved);
    onSaved();
  }

  return (
    <Panel aria-label={words.title}>
      <PanelHeader title={words.title} />
      <form noValidate onSubmit={submit} className="flex flex-col gap-3 px-inset pb-5">
        <div className="flex flex-wrap items-end gap-3">
          <Field label={words.clia} optional={words.optional} className="w-full max-w-80">
            {(control) => <Input {...control} maxLength={20} autoComplete="off" value={value} onChange={(event) => setValue(event.target.value)} />}
          </Field>
          <Button type="submit" pending={save.pending}>
            {words.save}
          </Button>
        </div>
        {save.error ? <InlineAlert tone="bad">{save.error}</InlineAlert> : null}
      </form>
    </Panel>
  );
}
