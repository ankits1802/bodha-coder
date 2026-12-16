import { folderName } from "@/components/shared/visit-folders/visitFolders";
import type { FolderKind, QueueBatch, QueueFolder } from "@/lib/api/types";

export interface QueueSection {
  id: string;
  name: string;
  total: number;
  ready: number;
  reading: number;
  failed: number;
  next_note_id: string | null;
  batch: QueueBatch | null;
}

export function batchSection(batch: QueueBatch): QueueSection {
  const { id, name, total, ready, reading, failed, next_note_id } = batch;
  return { id, name, total, ready, reading, failed, next_note_id, batch };
}

export function folderSection(folder: QueueFolder, kind: FolderKind): QueueSection {
  const { id, total, ready, reading, failed, next_note_id } = folder;
  return { id, name: folderName(folder, kind), total, ready, reading, failed, next_note_id, batch: null };
}
