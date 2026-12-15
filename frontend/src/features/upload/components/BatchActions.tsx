"use client";

import { useRouter } from "next/navigation";
import { MenuButton, type MenuItem } from "@/components/ui/MenuButton";
import type { UploadedBatch } from "@/lib/api/types";
import { formatCalendarDay } from "@/lib/format";
import { UPLOAD_TEXT } from "../strings";
import { batchQueueHref } from "../uploadHistory";

const words = UPLOAD_TEXT.history;

interface BatchActionsProps {
  batch: UploadedBatch;
  onVoid: (batch: UploadedBatch) => void;
}

export function BatchActions({ batch, onVoid }: BatchActionsProps) {
  const router = useRouter();
  const items: MenuItem[] = [
    { key: "open", label: words.openInQueue, onSelect: () => router.push(batchQueueHref(batch.run_id, batch.project_id)) },
    { key: "void", label: words.voidBatch, tone: "danger", onSelect: () => onVoid(batch) },
  ];
  return <MenuButton label={words.actionsFor(batch.provider_name, formatCalendarDay(batch.service_date))} items={items} />;
}
