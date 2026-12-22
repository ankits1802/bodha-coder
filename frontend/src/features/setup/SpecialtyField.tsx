"use client";

import { Field } from "@/components/ui/Field";
import { Select, type SelectOption } from "@/components/ui/Select";
import { useSpecialtyList } from "@/hooks/practiceLookups";
import type { SpecialtyOption } from "@/lib/api/types";
import { PROVIDER_TEXT } from "./strings";

const words = PROVIDER_TEXT.dialog;

export function specialtyChoices(listed: SpecialtyOption[], saved: string): { value: string; options: SelectOption[] } {
  const known = listed.find((specialty) => specialty.name.toLowerCase() === saved.trim().toLowerCase());
  const own = saved && !known ? [{ value: saved, label: saved }] : [];
  const options = listed.map((specialty) => ({ value: specialty.name, label: specialty.name, detail: specialty.covers }));
  return { value: known?.name ?? saved, options: [{ value: "", label: words.noSpecialty }, ...own, ...options] };
}

export function SpecialtyField({ value, onChange }: { value: string; onChange: (value: string) => void }) {
  const list = useSpecialtyList();
  const choices = specialtyChoices(list.state.status === "success" ? list.state.data : [], value);
  return (
    <Field label={words.specialty} optional={words.optional}>
      {(control) => <Select {...control} value={choices.value} options={choices.options} onChange={onChange} />}
    </Field>
  );
}
