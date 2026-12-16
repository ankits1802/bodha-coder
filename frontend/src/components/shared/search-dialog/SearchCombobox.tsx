"use client";

import { useId, type ReactNode } from "react";
import { Input } from "@/components/ui/Input";
import { optionId, useActiveOption } from "@/hooks/useActiveOption";

export const SEARCH_TEXT_MAX = 100;

export interface SearchListWiring {
  id: string;
  active: number;
  setActive: (index: number) => void;
}

interface SearchComboboxProps<T> {
  label: string;
  placeholder: string;
  value: string;
  options: readonly T[];
  onChange: (text: string) => void;
  onChoose: (option: T) => void;
  children: (list: SearchListWiring) => ReactNode;
}

export function SearchCombobox<T>({ label, placeholder, value, options, onChange, onChoose, children }: SearchComboboxProps<T>) {
  const listId = useId();
  const { current, setActive, onKeyDown } = useActiveOption(options, onChoose);
  const listed = options.length > 0;

  return (
    <div className="flex flex-col gap-3">
      <Input
        type="search"
        role="combobox"
        aria-label={label}
        aria-expanded={listed}
        aria-controls={listed ? listId : undefined}
        aria-autocomplete="list"
        aria-activedescendant={listed ? optionId(listId, current) : undefined}
        placeholder={placeholder}
        autoFocus
        maxLength={SEARCH_TEXT_MAX}
        value={value}
        onChange={(event) => {
          onChange(event.target.value);
          setActive(0);
        }}
        onKeyDown={onKeyDown}
      />
      {children({ id: listId, active: current, setActive })}
    </div>
  );
}
