"use client";

import { useSearchParams } from "next/navigation";
import { BackLink } from "@/components/ui/BackLink";
import type { BatchRef } from "@/lib/api/types";
import { FOLDERS_PARAM, queueBatchPath, queueFolderPath, type QueueBatchView } from "@/lib/paths";
import { folderAround, folderKindFrom, folderKindParam, folderName } from "./visitFolders";

const UPLOAD = "upload";

interface QueueBackLinkProps {
  batch: BatchRef | null;
  serviceDate: string;
  projectId: string | null;
}

export function QueueBackLink({ batch, serviceDate, projectId }: QueueBackLinkProps) {
  const params = useSearchParams();
  const grouping = params.get(FOLDERS_PARAM);
  const view: QueueBatchView = { lane: params.get("lane"), reason: params.get("reason"), project: projectId };
  const kind = folderKindFrom(grouping);
  const folder = grouping === UPLOAD ? null : folderAround(serviceDate, kind);
  if (folder) return <BackLink href={queueFolderPath(folder.id, { ...view, folders: folderKindParam(kind) })}>{folderName(folder, kind)}</BackLink>;
  if (!batch) return null;
  return <BackLink href={queueBatchPath(batch.id, { ...view, folders: grouping === UPLOAD ? UPLOAD : null })}>{batch.name}</BackLink>;
}
