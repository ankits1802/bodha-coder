"use client";

import { DateRange } from "@/components/ui/DateRange";
import { Panel, PanelHeader } from "@/components/ui/Panel";
import { RemoteView } from "@/components/ui/RemoteView";
import { useQueryParams } from "@/hooks/useQueryParams";
import { useRemote } from "@/hooks/useRemote";
import { getRoundAgreement } from "@/lib/api/quality";
import { addDays, isIsoDate } from "@/lib/dates";
import { QUALITY_TEXT } from "../strings";
import { RoundAgreementTable } from "./RoundAgreementTable";

const FROM_PARAM = "rounds_from";
const TO_PARAM = "rounds_to";
const DEFAULT_DAYS = 90;
const words = QUALITY_TEXT.rounds;
const REMOTE_TEXT = { loading: QUALITY_TEXT.loading, empty: words.empty, retry: QUALITY_TEXT.retry };

function chosenDay(text: string | null): string | null {
  return text !== null && isIsoDate(text) ? text : null;
}

export function RoundAgreementPanel({ today }: { today: string }) {
  const params = useQueryParams();
  const to = chosenDay(params.get(TO_PARAM)) ?? today;
  const from = chosenDay(params.get(FROM_PARAM)) ?? addDays(to, 1 - DEFAULT_DAYS) ?? to;
  const report = useRemote(`round-agreement:${from}:${to}`, () => getRoundAgreement(from, to));
  const range = (
    <DateRange
      variant="filter"
      start={from}
      end={to}
      labels={{ start: words.from, end: words.to }}
      max={today}
      today={today}
      onChange={(next) => {
        if (next.start && next.end) params.update({ [FROM_PARAM]: next.start, [TO_PARAM]: next.end });
      }}
    />
  );
  return (
    <Panel aria-label={words.title}>
      <PanelHeader title={words.title} actions={range} />
      <RemoteView
        state={report.state}
        text={REMOTE_TEXT}
        isEmpty={(data) => data.groups.every((group) => group.rounds === 0)}
        onRetry={report.reload}
      >
        {(data) => <RoundAgreementTable groups={data.groups} />}
      </RemoteView>
    </Panel>
  );
}
