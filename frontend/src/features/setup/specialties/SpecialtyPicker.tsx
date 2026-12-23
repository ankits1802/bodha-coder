"use client";

import { useState } from "react";
import { EmptyState } from "@/components/ui/EmptyState";
import { Panel } from "@/components/ui/Panel";
import { SearchField } from "@/components/ui/SearchField";
import type { SpecialtySummary } from "@/lib/api/types";
import { matching } from "./specialtyDraft";
import { SPECIALTY_TEXT } from "./strings";

const words = SPECIALTY_TEXT;

interface SpecialtyPickerProps {
  specialties: readonly SpecialtySummary[];
  selected: string;
  onSelect: (key: string) => void;
}

function Row({ item, active, onSelect }: { item: SpecialtySummary; active: boolean; onSelect: () => void }) {
  return (
    <button
      type="button"
      aria-current={active ? "true" : undefined}
      onClick={onSelect}
      className={`flex min-h-10 w-full cursor-pointer items-center justify-between gap-2.5 border-0 px-3.5 py-2 text-left text-body text-label ${active ? "bg-nav-hover font-medium" : "bg-transparent hover:bg-muted-panel"}`}
    >
      <span className="min-w-0">{item.name}</span>
      <span className="flex flex-none flex-col items-end text-footnote font-normal text-secondary">
        {item.edited ? <span>{words.edited}</span> : null}
        {item.providers > 0 ? <span className="tabular-nums">{words.providers(item.providers)}</span> : null}
      </span>
    </button>
  );
}

export function SpecialtyPicker({ specialties, selected, onSelect }: SpecialtyPickerProps) {
  const [typed, setTyped] = useState("");
  const shown = matching(specialties, typed);
  return (
    <Panel as="nav" aria-label={words.listTitle} className="min-w-0 flex-[1_1_15rem] lg:max-w-75">
      <div className="p-3">
        <SearchField label={words.search} className="w-full" value={typed} onChange={(event) => setTyped(event.target.value)} />
      </div>
      {shown.length === 0 ? (
        <EmptyState title={words.noMatch} size="sm" />
      ) : (
        <ul className="m-0 max-h-60 list-none overflow-y-auto p-0 lg:max-h-160">
          {shown.map((item) => (
            <li key={item.key} className="border-t border-hairline">
              <Row item={item} active={item.key === selected} onSelect={() => onSelect(item.key)} />
            </li>
          ))}
        </ul>
      )}
    </Panel>
  );
}
