"use client";

import { Button } from "@/components/ui/Button";
import { InlineAlert } from "@/components/ui/InlineAlert";
import { StatusDot } from "@/components/ui/StatusDot";
import { useAction } from "@/hooks/useAction";
import { checkSample } from "@/lib/api/rounds";
import type { NoteDetail } from "@/lib/api/types";
import { LEVEL_GROUP_LABELS, LEVEL_GROUP_TONES } from "@/lib/labels";
import { REVIEW_TEXT } from "../strings";

const WORDS = REVIEW_TEXT.sample;

interface SampleBarProps {
  detail: NoteDetail;
  canCheck: boolean;
  onChecked: () => void;
}

export function SampleBar({ detail, canCheck, onChecked }: SampleBarProps) {
  const sample = detail.sample;
  const check = useAction((agreed: boolean) => checkSample(sample?.round_id ?? "", detail.note.id, agreed));
  if (!sample) return null;

  async function mark(agreed: boolean): Promise<void> {
    if ((await check.run(agreed)).ok) onChecked();
  }

  return (
    <section aria-label={WORDS.label} className="flex flex-wrap items-center justify-between gap-3 rounded-panel bg-surface px-5 py-3.5 shadow-panel">
      <StatusDot tone={LEVEL_GROUP_TONES[sample.level_group]}>{WORDS.title(LEVEL_GROUP_LABELS[sample.level_group])}</StatusDot>
      {sample.result ? (
        <StatusDot tone={sample.result === "agreed" ? "ok" : "bad"}>{WORDS.results[sample.result]}</StatusDot>
      ) : canCheck ? (
        <span className="flex gap-2">
          <Button size="sm" pending={check.pending} onClick={() => void mark(true)}>
            {WORDS.right}
          </Button>
          <Button size="sm" variant="plain" disabled={check.pending} onClick={() => void mark(false)}>
            {WORDS.wrong}
          </Button>
        </span>
      ) : null}
      {check.error ? <InlineAlert tone="bad">{check.error}</InlineAlert> : null}
    </section>
  );
}
