"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { AreaGuard } from "@/components/shared/AreaGuard";
import { batchCounts } from "@/components/shared/batchProgress";
import { prefetchNoteDetail } from "@/components/shared/noteDetail";
import { useShortcuts } from "@/components/shared/shortcuts/useShortcuts";
import { PageHeader } from "@/components/ui/PageHeader";
import { RemoteView } from "@/components/ui/RemoteView";
import { useNow } from "@/hooks/useNow";
import { usePlaceNames } from "@/hooks/usePlaceNames";
import { useWhileReading } from "@/hooks/useWhileReading";
import { useRemote, type Remote } from "@/hooks/useRemote";
import type { TodayFigures, TodaySummary, User } from "@/lib/api/types";
import { getToday, getTodayFigures } from "@/lib/api/work";
import { formatDay } from "@/lib/format";
import { canDo, canUse } from "@/lib/roles";
import { useSession } from "@/lib/session/useSession";
import { FirstRunChecklist } from "./checklist/FirstRunChecklist";
import { useFirstRun } from "./checklist/useFirstRun";
import { AssignedTrainingCard } from "./components/AssignedTrainingCard";
import { BeingRead } from "./components/BeingRead";
import { FigureCells } from "./components/FigureCells";
import { LaneCells } from "./components/LaneCells";
import { TodayActions } from "./components/TodayActions";
import { UpNext } from "./components/UpNext";
import { TODAY_TEXT } from "./strings";
import { GroupCells } from "./components/GroupCells";
import { startFor } from "./todayStart";

const REMOTE_TEXT = { loading: TODAY_TEXT.loading, empty: TODAY_TEXT.empty, retry: TODAY_TEXT.retry };
const FIGURES_KEY = "today-figures";

interface TodayBodyProps {
  data: TodaySummary;
  user: User;
  figures: Remote<TodayFigures> | null;
}

function TodayBody({ data, user, figures }: TodayBodyProps) {
  const placeNames = usePlaceNames();
  const role = user.role;
  return (
    <>
      <LaneCells counts={data.lanes} reasons={data.provider_reasons} user={user} />
      <div className="flex flex-wrap items-start gap-6">
        {canUse(role, "queue") ? <UpNext rows={data.next_up} placeNames={placeNames} /> : null}
        <BeingRead
          batches={data.batches}
          more={data.more_batches}
          placeNames={placeNames}
          canUpload={canUse(role, "upload")}
          canOpenQueue={canUse(role, "queue")}
        />
      </div>
      <GroupCells counts={data.groups} user={user} />
      {figures ? <FigureCells remote={figures} user={user} /> : null}
    </>
  );
}

function TodayContent({ user }: { user: User }) {
  const router = useRouter();
  const today = useRemote("today", getToday);
  const checks = canDo(user.role, "approve");
  const figures = useRemote(checks ? FIGURES_KEY : null, getTodayFigures);
  const now = useNow();
  useWhileReading(today.state.status === "success" && today.state.data.batches.some((batch) => batchCounts(batch).pending > 0), today.reload);
  const summary = today.state.status === "success" ? today.state.data : null;
  const start = summary ? startFor(user.role, summary, user.id) : null;
  const firstRun = useFirstRun(user.role === "admin");
  const checklistLeads = summary !== null && start === null;
  const noteId = start?.noteId ?? null;
  useShortcuts("today", { startReviewing: start ? () => router.push(start.href) : undefined });

  useEffect(() => {
    if (noteId) prefetchNoteDetail(noteId);
  }, [noteId]);
  return (
    <>
      <PageHeader
        title={TODAY_TEXT.title}
        subtitle={formatDay(now, "full")}
        actions={<TodayActions role={user.role} start={start} uploadLeads={checklistLeads && firstRun.status !== "loading" && !firstRun.shown} />}
      />
      <FirstRunChecklist firstRun={firstRun} lead={checklistLeads} />
      <AssignedTrainingCard enabled={canUse(user.role, "queue")} />
      <RemoteView state={today.state} text={REMOTE_TEXT} onRetry={today.reload}>
        {(data) => <TodayBody data={data} user={user} figures={checks ? figures : null} />}
      </RemoteView>
    </>
  );
}

export function TodayScreen() {
  const { user } = useSession();
  return <AreaGuard area="today">{user ? <TodayContent user={user} /> : null}</AreaGuard>;
}
