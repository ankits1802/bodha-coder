import type { StatusTone } from "@/components/ui/StatusDot";
import type { LevelGroup } from "@/lib/api/types";

export const LEVEL_GROUP_TONES: Record<LevelGroup, StatusTone> = {
  level_correct: "ok",
  billed_lower: "warn",
  billed_higher: "bad",
};
