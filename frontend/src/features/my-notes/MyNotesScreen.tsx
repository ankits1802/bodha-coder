"use client";

import { AreaGuard } from "@/components/shared/AreaGuard";
import { PageHeader } from "@/components/ui/PageHeader";
import { RemoteView } from "@/components/ui/RemoteView";
import { StatCell, StatGrid } from "@/components/ui/StatGrid";
import { useRemote } from "@/hooks/useRemote";
import { getMyNotes } from "@/lib/api/myNotes";
import type { MyNotes } from "@/lib/api/types";
import { formatCount } from "@/lib/format";
import { MyNoteRows } from "./MyNoteRows";
import { MY_NOTES_TEXT } from "./strings";

export const MY_NOTES_KEY = "my-notes";
const REMOTE_TEXT = { loading: MY_NOTES_TEXT.loading, empty: "", retry: MY_NOTES_TEXT.retry };

export function MyNotesView({ data }: { data: MyNotes }) {
  return (
    <>
      <MyNoteRows kind="needsYou" rows={data.needs_you} />
      <MyNoteRows kind="waiting" rows={data.waiting} />
      <StatGrid label={MY_NOTES_TEXT.doneThisMonth}>
        <StatCell label={MY_NOTES_TEXT.doneThisMonth} value={formatCount(data.done_this_month)} note={MY_NOTES_TEXT.levelCorrect} />
      </StatGrid>
    </>
  );
}

function MyNotesPage() {
  const remote = useRemote(MY_NOTES_KEY, getMyNotes);
  const practice = remote.state.status === "success" ? remote.state.data.practice_name : undefined;
  return (
    <>
      <PageHeader title={MY_NOTES_TEXT.title} subtitle={practice} />
      <RemoteView state={remote.state} text={REMOTE_TEXT} onRetry={remote.reload}>
        {(data) => <MyNotesView data={data} />}
      </RemoteView>
    </>
  );
}

export function MyNotesScreen() {
  return (
    <AreaGuard area="myNotes">
      <MyNotesPage />
    </AreaGuard>
  );
}
