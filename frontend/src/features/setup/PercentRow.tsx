"use client";

import { useId } from "react";
import { NumberInput } from "@/components/ui/Input";
import { SegmentedControl, type Segment } from "@/components/ui/SegmentedControl";
import { SAMPLE_PRESETS, type SampleChoice } from "./reviewSettingsForm";
import { SETUP_TEXT } from "./strings";

const WORDS = SETUP_TEXT.review;
const SEGMENTS: Segment<SampleChoice>[] = [...SAMPLE_PRESETS, "other" as const].map((value) => ({ value, label: WORDS.presets[value] }));

interface Presets {
  choice: SampleChoice;
  onChoose: (choice: SampleChoice) => void;
}

interface PercentRowProps {
  label: string;
  fieldLabel: string;
  value: string;
  error: string | null;
  presets?: Presets;
  onChange: (text: string) => void;
  onLeave: () => void;
}

export function PercentRow({ label, fieldLabel, value, error, presets, onChange, onLeave }: PercentRowProps) {
  const errorId = useId();
  const typed = presets === undefined || presets.choice === "other";
  return (
    <div className="flex min-h-12 flex-wrap items-center justify-between gap-x-4 gap-y-2 border-t border-hairline px-4 py-2 text-body">
      <span>{label}</span>
      <span className="flex flex-wrap items-center justify-end gap-3">
        {presets ? <SegmentedControl label={label} value={presets.choice} segments={SEGMENTS} onChange={presets.onChoose} /> : null}
        {typed ? (
          <span className="flex items-center gap-1.5">
            <NumberInput
              aria-label={fieldLabel}
              aria-invalid={error ? true : undefined}
              aria-describedby={error ? errorId : undefined}
              value={value}
              onChange={(event) => onChange(event.target.value)}
              onBlur={onLeave}
            />
            <span aria-hidden="true">{WORDS.percentSign}</span>
          </span>
        ) : null}
      </span>
      {error ? (
        <span id={errorId} className="basis-full text-footnote text-bad-text">
          {error}
        </span>
      ) : null}
    </div>
  );
}
