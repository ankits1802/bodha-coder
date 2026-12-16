import type { FolderKind } from "@/lib/api/types";

export const FOLDER_TEXT = {
  groupBy: "Group by",
  kinds: { month: "Visit month", week: "Visit week" } satisfies Record<FolderKind, string>,
} as const;
