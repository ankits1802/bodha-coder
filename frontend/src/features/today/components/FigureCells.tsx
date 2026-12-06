import { LEVEL_GROUP_TONES } from "@/components/shared/levelGroups";
import { ErrorState } from "@/components/ui/ErrorState";
import { Panel } from "@/components/ui/Panel";
import { StatCell, StatGrid } from "@/components/ui/StatGrid";
import type { Remote } from "@/hooks/useRemote";
import { urlFor } from "@/lib/api/client";
import type { LevelShare, TodayFigures } from "@/lib/api/types";
import { formatCount, formatPercent, ratio } from "@/lib/format";
import { LEVEL_GROUP_LABELS } from "@/lib/labels";
import { reachableHref, type SessionUser } from "@/lib/roles";
import { TODAY_TEXT } from "../strings";

const WORDS = TODAY_TEXT.figures;
const LONG_WAIT_QUERY = { lane: "provider", reason: "waiting_on_provider", long_wait: "1" } as const;

interface FigureCellsProps {
  remote: Remote<TodayFigures>;
  user: SessionUser;
}

function hasFigures(figures: TodayFigures): boolean {
  return figures.level_correct_week !== null || figures.samples.length > 0 || figures.long_wait !== null;
}

function ShareCell({ share }: { share: LevelShare }) {
  const note = share.read > 0 ? WORDS.shareOf(formatCount(share.correct), formatCount(share.read)) : WORDS.noneRead;
  return <StatCell label={WORDS.share} value={formatPercent(ratio(share.correct, share.read))} note={note} />;
}

function Figures({ figures, user }: { figures: TodayFigures; user: SessionUser }) {
  return (
    <StatGrid label={WORDS.label}>
      {figures.level_correct_week ? <ShareCell share={figures.level_correct_week} /> : null}
      {figures.samples.map((sample) => (
        <StatCell
          key={sample.level_group}
          label={WORDS.samples(LEVEL_GROUP_LABELS[sample.level_group])}
          tone={LEVEL_GROUP_TONES[sample.level_group]}
          value={formatCount(sample.waiting)}
          href={reachableHref(user, "queue", urlFor("/queue", { group: sample.level_group }))}
        />
      ))}
      {figures.long_wait === null ? null : (
        <StatCell
          label={WORDS.longWait}
          value={formatCount(figures.long_wait)}
          href={reachableHref(user, "queue", urlFor("/queue", LONG_WAIT_QUERY))}
        />
      )}
    </StatGrid>
  );
}

export function FigureCells({ remote, user }: FigureCellsProps) {
  const state = remote.state;
  if (state.status === "loading") return null;
  if (state.status === "error") {
    return (
      <Panel aria-label={WORDS.label}>
        <ErrorState message={state.error} retryLabel={TODAY_TEXT.retry} onRetry={remote.reload} />
      </Panel>
    );
  }
  if (!hasFigures(state.data)) return null;
  return <Figures figures={state.data} user={user} />;
}
