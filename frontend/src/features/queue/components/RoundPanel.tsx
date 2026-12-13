"use client";

import Link from "next/link";
import { useState } from "react";
import { LEVEL_GROUP_TONES } from "@/components/shared/levelGroups";
import { SampleCheckButtons } from "@/components/shared/sample-check/SampleCheckButtons";
import { SAMPLE_CHECK_TEXT } from "@/components/shared/sample-check/strings";
import { Button } from "@/components/ui/Button";
import { InlineAlert } from "@/components/ui/InlineAlert";
import { Panel, PanelHeader } from "@/components/ui/Panel";
import { RemoteView } from "@/components/ui/RemoteView";
import { StatusDot } from "@/components/ui/StatusDot";
import { useAction } from "@/hooks/useAction";
import { useRemote } from "@/hooks/useRemote";
import { approveRound, checkSample, drawRound, getGroupRound } from "@/lib/api/rounds";
import type { GroupRound, RoundApproved, RoundSample, SampledGroup, SampleResult } from "@/lib/api/types";
import { formatCalendarDay } from "@/lib/format";
import { LEVEL_GROUP_LABELS } from "@/lib/labels";
import { noteHref } from "../queueRules";
import { QUEUE_TEXT } from "../strings";

const WORDS = QUEUE_TEXT.round;

interface RoundPanelProps {
  group: SampledGroup;
  projectId: string;
  canAct: boolean;
  onApproved: () => void;
}

interface SampleRowProps {
  sample: RoundSample;
  roundId: string;
  projectId: string;
  canAct: boolean;
  onChecked: (round: GroupRound) => void;
}

function SampleRow({ sample, roundId, projectId, canAct, onChecked }: SampleRowProps) {
  const check = useAction((result: SampleResult) => checkSample(roundId, sample.note_id, result));
  const name = sample.patient_name ?? WORDS.unnamed;

  async function mark(result: SampleResult): Promise<void> {
    const outcome = await check.run(result);
    if (outcome.ok) onChecked(outcome.value);
  }

  return (
    <li className="flex flex-wrap items-center justify-between gap-3 border-t border-hairline px-4 py-2.5">
      <span className="flex min-w-0 flex-col">
        <Link href={noteHref(sample.note_id, undefined, undefined, projectId)} className="font-medium hover:underline">
          {name}
        </Link>
        <span className="text-footnote text-secondary">{WORDS.sampleLine(sample.provider_name, formatCalendarDay(sample.service_date))}</span>
      </span>
      {sample.result ? (
        <StatusDot tone={sample.result === "agreed" ? "ok" : "bad"}>{SAMPLE_CHECK_TEXT.results[sample.result]}</StatusDot>
      ) : canAct ? (
        <SampleCheckButtons name={name} pending={check.pending} onCheck={(result) => void mark(result)} />
      ) : (
        <StatusDot tone="neutral">{WORDS.waiting}</StatusDot>
      )}
      {check.error ? <InlineAlert tone="bad">{check.error}</InlineAlert> : null}
    </li>
  );
}

export function RoundPanel({ group, projectId, canAct, onApproved }: RoundPanelProps) {
  const scope = projectId || undefined;
  const remote = useRemote(`round:${group}:${projectId}`, () => getGroupRound(group, scope));
  const draw = useAction(() => drawRound(group, scope));
  const approve = useAction((roundId: string) => approveRound(roundId));
  const [done, setDone] = useState<RoundApproved | null>(null);
  const text = { loading: WORDS.loading, empty: "", retry: WORDS.retry };
  const label = WORDS.label(LEVEL_GROUP_LABELS[group]);

  async function start(): Promise<void> {
    setDone(null);
    const outcome = await draw.run();
    if (outcome.ok) remote.replace(outcome.value);
  }

  async function finish(roundId: string): Promise<void> {
    const outcome = await approve.run(roundId);
    if (!outcome.ok) return;
    setDone(outcome.value);
    remote.reload();
    onApproved();
  }

  return (
    <Panel aria-label={label}>
      <PanelHeader title={<StatusDot tone={LEVEL_GROUP_TONES[group]}>{label}</StatusDot>} />
      <RemoteView state={remote.state} text={text} onRetry={remote.reload}>
        {(view) => (
          <>
            <div className="flex flex-wrap items-center justify-between gap-3 px-4 pb-3">
              <span className="text-body text-secondary">{WORDS.summary(view)}</span>
              {canAct && view.round === null && view.percent > 0 && view.waiting > 0 ? (
                <Button size="sm" pending={draw.pending} onClick={() => void start()}>
                  {WORDS.draw}
                </Button>
              ) : null}
              {canAct && view.round?.status === "approvable" ? (
                <Button size="sm" variant="primary" pending={approve.pending} onClick={() => void finish(view.round?.id ?? "")}>
                  {(scope ? WORDS.confirm : WORDS.approve)(view.round.next_page, view.round.notes)}
                </Button>
              ) : null}
            </div>
            {done ? <InlineAlert tone="ok">{(scope ? WORDS.confirmed : WORDS.approved)(done)}</InlineAlert> : null}
            {view.ended && !done ? <InlineAlert tone="warn">{WORDS.ended}</InlineAlert> : null}
            {draw.error ? <InlineAlert tone="bad">{draw.error}</InlineAlert> : null}
            {approve.error ? <InlineAlert tone="bad">{approve.error}</InlineAlert> : null}
            {view.round ? (
              <ul className="m-0 list-none p-0">
                {view.round.samples.map((sample) => (
                  <SampleRow key={sample.note_id} sample={sample} roundId={view.round?.id ?? ""} projectId={projectId} canAct={canAct} onChecked={remote.replace} />
                ))}
              </ul>
            ) : null}
          </>
        )}
      </RemoteView>
    </Panel>
  );
}
