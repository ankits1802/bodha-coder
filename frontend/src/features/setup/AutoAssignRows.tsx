"use client";

import { Disclosure } from "@/components/ui/Disclosure";
import { EmptyState } from "@/components/ui/EmptyState";
import { Toggle } from "@/components/ui/Toggle";
import type { CoderOption } from "@/lib/api/types";
import { chosenAfter, isChosen, isLastChosen } from "./coderChoice";
import { SETUP_TEXT } from "./strings";

const WORDS = SETUP_TEXT.review;

interface CoderChoiceProps {
  chosen: readonly string[];
  coders: readonly CoderOption[];
  onChange: (chosen: string[]) => void;
}

interface AutoAssignRowsProps extends CoderChoiceProps {
  on: boolean;
  onSwitch: (on: boolean) => void;
}

function coderSummary(chosen: readonly string[], coders: readonly CoderOption[]): string {
  if (coders.length === 0) return WORDS.noCoders;
  return chosen.length === 0 ? WORDS.allCoders : WORDS.someCoders(chosen.length, coders.length);
}

function CoderChoice({ chosen, coders, onChange }: CoderChoiceProps) {
  const summary = coderSummary(chosen, coders);
  return (
    <Disclosure title={WORDS.coders} aside={summary} className="px-3">
      {coders.length === 0 ? <EmptyState title={WORDS.noCoders} size="sm" /> : null}
      {coders.map((coder) => (
        <div key={coder.id} className="flex min-h-10 items-center justify-between gap-3 px-1 text-body">
          <span>{coder.name}</span>
          <Toggle
            label={WORDS.coderToggle(coder.name)}
            checked={isChosen(chosen, coder.id)}
            disabled={isLastChosen(chosen, coders, coder.id)}
            onChange={(on) => onChange(chosenAfter(chosen, coders, coder.id, on))}
          />
        </div>
      ))}
    </Disclosure>
  );
}

export function AutoAssignRows({ on, onSwitch, ...choice }: AutoAssignRowsProps) {
  return (
    <>
      <div className="flex min-h-12 items-center justify-between gap-3 border-t border-hairline px-4 text-body">
        <span>{WORDS.autoAssign}</span>
        <Toggle label={WORDS.autoAssign} checked={on} onChange={onSwitch} />
      </div>
      {on ? <CoderChoice {...choice} /> : null}
    </>
  );
}
