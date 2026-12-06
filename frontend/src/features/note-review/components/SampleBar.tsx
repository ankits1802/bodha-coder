"use client";

import { SampleCheckButtons } from "@/components/shared/sample-check/SampleCheckButtons";
import { SAMPLE_CHECK_TEXT } from "@/components/shared/sample-check/strings";
import { InlineAlert } from "@/components/ui/InlineAlert";
import { StatusDot } from "@/components/ui/StatusDot";
import { useAction } from "@/hooks/useAction";
import { checkSample } from "@/lib/api/rounds";
import type { NoteDetail, SampleResult } from "@/lib/api/types";
import { LEVEL_GROUP_TONES } from "@/components/shared/levelGroups";
import { REVIEW_TEXT } from "../strings";

const WORDS = REVIEW_TEXT.sample;

interface SampleBarProps {
  detail: NoteDetail;
  canCheck: boolean;
  onChecked: () => void;
}

export function SampleBar({ detail, canCheck, onChecked }: SampleBarProps) {
  const sample = detail.sample;
  const check = useAction((result: SampleResult) => checkSample(sample?.round_id ?? "", detail.note.id, result));
  if (!sample) return null;

  async function mark(result: SampleResult): Promise<void> {
    if ((await check.run(result)).ok) onChecked();
  }

  return (
    <section aria-label={WORDS.label} className="flex flex-wrap items-center justify-between gap-3 rounded-panel bg-surface px-5 py-3.5 shadow-panel">
      <StatusDot tone={LEVEL_GROUP_TONES[sample.level_group]}>{WORDS.titles[sample.level_group]}</StatusDot>
      {sample.result ? (
        <StatusDot tone={sample.result === "agreed" ? "ok" : "bad"}>{SAMPLE_CHECK_TEXT.results[sample.result]}</StatusDot>
      ) : canCheck ? (
        <SampleCheckButtons name={detail.note.patient_name ?? WORDS.thisNote} pending={check.pending} onCheck={(result) => void mark(result)} />
      ) : null}
      {check.error ? <InlineAlert tone="bad">{check.error}</InlineAlert> : null}
    </section>
  );
}
