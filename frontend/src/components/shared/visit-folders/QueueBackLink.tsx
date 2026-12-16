"use client";

import { useSearchParams } from "next/navigation";
import { BackLink } from "@/components/ui/BackLink";
import type { BatchRef } from "@/lib/api/types";
import { isLaneReason } from "@/lib/labels";
import { BATCH_PARAM, FOLDERS_PARAM, queueBatchPath, queueFolderPath, type QueueBatchView } from "@/lib/paths";
import { placeFrom } from "@/lib/queuePlace";
import { folderAround, folderKindFrom, folderName } from "./visitFolders";

const UPLOAD = "upload";

interface QueueBackLinkProps {
  batch: BatchRef | null;
  serviceDate: string;
  projectId: string | null;
}

export function QueueBackLink({ batch, serviceDate, projectId }: QueueBackLinkProps) {
  const params = useSearchParams();
  const grouping = params.get(FOLDERS_PARAM);
  const reason = params.get("reason");
  const place = placeFrom(params, isLaneReason(reason) ? reason : null);
  const view: QueueBatchView = { lane: params.get("lane"), reason, project: projectId, batch: params.get(BATCH_PARAM), place };
  const kind = folderKindFrom(grouping);
  const folder = grouping === UPLOAD ? null : folderAround(serviceDate, kind);
  if (folder) return <BackLink href={queueFolderPath(folder.id, { ...view, folders: kind })}>{folderName(folder, kind)}</BackLink>;
  if (!batch) return null;
  return <BackLink href={queueBatchPath(batch.id, { ...view, folders: grouping === UPLOAD ? UPLOAD : null })}>{batch.name}</BackLink>;
}
