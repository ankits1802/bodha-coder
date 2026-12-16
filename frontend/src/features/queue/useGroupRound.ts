"use client";

import { useRemote, type Remote } from "@/hooks/useRemote";
import { getGroupRound } from "@/lib/api/rounds";
import type { GroupRound, LevelGroup, SampledGroup } from "@/lib/api/types";

export function sampledGroup(group: LevelGroup | undefined): SampledGroup | null {
  return group === "level_correct" || group === "billed_lower" ? group : null;
}

export function useGroupRound(group: SampledGroup | null, projectId: string): Remote<GroupRound> {
  return useRemote(group ? `round:${group}:${projectId}` : null, () => getGroupRound(group ?? "level_correct", projectId || undefined));
}

export function roundApprovable(round: Remote<GroupRound>, canAct: boolean): boolean {
  return canAct && round.state.status === "success" && round.state.data.round?.status === "approvable";
}
