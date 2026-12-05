import { LEVEL_GROUP_TONES } from "@/components/shared/levelGroups";
import { StatCell, StatGrid } from "@/components/ui/StatGrid";
import { urlFor } from "@/lib/api/client";
import type { GroupCounts } from "@/lib/api/types";
import { formatCount } from "@/lib/format";
import { LEVEL_GROUPS, LEVEL_GROUP_LABELS } from "@/lib/labels";
import { reachableHref, type SessionUser } from "@/lib/roles";
import { TODAY_TEXT } from "../strings";

export function GroupCells({ counts, user }: { counts: GroupCounts; user: SessionUser }) {
  return (
    <StatGrid label={TODAY_TEXT.groupsLabel}>
      {LEVEL_GROUPS.map((group) => (
        <StatCell
          key={group}
          label={LEVEL_GROUP_LABELS[group]}
          tone={LEVEL_GROUP_TONES[group]}
          value={formatCount(counts[group].total)}
          note={TODAY_TEXT.dueSoon(formatCount(counts[group].due_soon))}
          href={reachableHref(user, "queue", urlFor("/queue", { group }))}
        />
      ))}
    </StatGrid>
  );
}
