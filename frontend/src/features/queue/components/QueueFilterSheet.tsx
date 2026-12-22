"use client";

import { useState } from "react";
import { Button } from "@/components/ui/Button";
import { Dialog } from "@/components/ui/Dialog";
import { Field } from "@/components/ui/Field";
import { Select } from "@/components/ui/Select";
import type { QueryChanges } from "@/hooks/useQueryParams";
import { CLEARED_FILTERS, type FilterField } from "../queueFilterFields";
import { QUEUE_TEXT } from "../strings";

const WORDS = QUEUE_TEXT.filters;

interface QueueFilterSheetProps {
  fields: FilterField[];
  on: number;
  onChange: (changes: QueryChanges) => void;
}

export function QueueFilterSheet({ fields, on, onChange }: QueueFilterSheetProps) {
  const [open, setOpen] = useState(false);
  const close = () => setOpen(false);
  return (
    <span className="sm:hidden">
      <Button variant="secondary" aria-haspopup="dialog" onClick={() => setOpen(true)}>
        {WORDS.button(on)}
      </Button>
      <Dialog
        open={open}
        onClose={close}
        title={WORDS.title}
        footer={
          <>
            {on > 0 ? (
              <Button variant="plain" onClick={() => onChange(CLEARED_FILTERS)}>
                {WORDS.clear}
              </Button>
            ) : null}
            <Button variant="primary" onClick={close}>
              {WORDS.done}
            </Button>
          </>
        }
      >
        {fields.map((field) => (
          <Field key={field.label} label={field.label}>
            {(control) => <Select {...control} value={field.value} options={field.options} onChange={(value) => onChange(field.changes(value))} />}
          </Field>
        ))}
      </Dialog>
    </span>
  );
}
