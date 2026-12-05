"use client";

import { Panel, PanelHeader } from "@/components/ui/Panel";
import { RemoteView } from "@/components/ui/RemoteView";
import { useRemote } from "@/hooks/useRemote";
import { getRepeatVisits } from "@/lib/api/practice";
import { RepeatVisitsForm } from "./RepeatVisitsForm";
import { SETUP_TEXT } from "./strings";

const WORDS = SETUP_TEXT.repeatVisits;
const REMOTE_TEXT = { loading: WORDS.loading, empty: WORDS.empty, retry: WORDS.retry };

export function RepeatVisitsPanel() {
  const settings = useRemote("repeat-visits", getRepeatVisits);
  return (
    <Panel aria-label={WORDS.title}>
      <PanelHeader title={WORDS.title} />
      <RemoteView state={settings.state} text={REMOTE_TEXT} onRetry={settings.reload}>
        {(stored) => <RepeatVisitsForm stored={stored} onSaved={settings.replace} />}
      </RemoteView>
    </Panel>
  );
}
