"use client";

import Link from "next/link";
import { Button } from "@/components/ui/Button";
import { InlineAlert } from "@/components/ui/InlineAlert";
import { Panel, PanelHeader } from "@/components/ui/Panel";
import { RemoteView } from "@/components/ui/RemoteView";
import { StatusDot } from "@/components/ui/StatusDot";
import { useAction } from "@/hooks/useAction";
import { useRemote } from "@/hooks/useRemote";
import { approveRound, checkSample, drawRound, getGroupRound } from "@/lib/api/rounds";
import type { GroupRound, RoundSample, SampledGroup } from "@/lib/api/types";
import { formatCalendarDay } from "@/lib/format";
import { LEVEL_GROUP_LABELS, LEVEL_GROUP_TONES } from "@/lib/labels";
import { notePath } from "@/lib/paths";
import { QUEUE_TEXT } from "../strings";

const WORDS = QUEUE_TEXT.round;

interface RoundPanelProps {
  group: SampledGroup;
  canAct: boolean;
  onApproved: () => void;
}

function SampleRow({ sample, roundId, canAct, onChecked }: { sample: RoundSample; roundId: string; canAct: boolean; onChecked: (round: GroupRound) => void }) {
  const check = useAction((agreed: boolean) => checkSample(roundId, sample.note_id, agreed));
  const name = sample.patient_name ?? WORDS.unnamed;

  async function mark(agreed: boolean): Promise<void> {
    const outcome = await check.run(agreed);
    if (outcome.ok) onChecked(outcome.value);
  }

  return (
    <li className="flex flex-wrap items-center justify-between gap-3 border-t border-hairline px-4 py-2.5">
      <span className="flex min-w-0 flex-col">
        <Link href={notePath(sample.note_id)} className="font-medium hover:underline">
          {name}
        </Link>
        <span className="text-footnote text-secondary">{WORDS.sampleLine(sample.provider_name, formatCalendarDay(sample.service_date))}</span>
      </span>
      {sample.result ? (
        <StatusDot tone={sample.result === "agreed" ? "ok" : "bad"}>{WORDS.results[sample.result]}</StatusDot>
      ) : canAct ? (
        <span className="flex gap-2">
          <Button size="sm" aria-label={WORDS.rightFor(name)} pending={check.pending} onClick={() => void mark(true)}>
            {WORDS.right}
          </Button>
          <Button size="sm" variant="plain" aria-label={WORDS.wrongFor(name)} disabled={check.pending} onClick={() => void mark(false)}>
            {WORDS.wrong}
          </Button>
        </span>
      ) : (
        <StatusDot tone="neutral">{WORDS.waiting}</StatusDot>
      )}
      {check.error ? <InlineAlert tone="bad">{check.error}</InlineAlert> : null}
    </li>
  );
}

export function RoundPanel({ group, canAct, onApproved }: RoundPanelProps) {
  const remote = useRemote(`round:${group}`, () => getGroupRound(group));
  const draw = useAction(() => drawRound(group));
  const approve = useAction((roundId: string) => approveRound(roundId));
  const text = { loading: WORDS.loading, empty: "", retry: WORDS.retry };

  async function start(): Promise<void> {
    const outcome = await draw.run();
    if (outcome.ok) remote.replace(outcome.value);
  }

  async function finish(roundId: string): Promise<void> {
    const outcome = await approve.run(roundId);
    if (!outcome.ok) return;
    remote.reload();
    onApproved();
  }

  return (
    <Panel aria-label={WORDS.label(LEVEL_GROUP_LABELS[group])}>
      <PanelHeader title={<StatusDot tone={LEVEL_GROUP_TONES[group]}>{WORDS.label(LEVEL_GROUP_LABELS[group])}</StatusDot>} />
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
                  {WORDS.approve(view.round.notes)}
                </Button>
              ) : null}
            </div>
            {draw.error ? <InlineAlert tone="bad">{draw.error}</InlineAlert> : null}
            {approve.error ? <InlineAlert tone="bad">{approve.error}</InlineAlert> : null}
            {view.round ? (
              <ul className="m-0 list-none p-0">
                {view.round.samples.map((sample) => (
                  <SampleRow key={sample.note_id} sample={sample} roundId={view.round?.id ?? ""} canAct={canAct} onChecked={remote.replace} />
                ))}
              </ul>
            ) : null}
          </>
        )}
      </RemoteView>
    </Panel>
  );
}
