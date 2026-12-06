import type { UploadEntry } from "./uploadEntries";

export interface ChunkLimits {
  files: number;
  bytes: number;
}

const MEGABYTE = 1024 * 1024;

export const PREVIEW_CHUNK: ChunkLimits = { files: 20, bytes: 20 * MEGABYTE };
export const UPLOAD_CHUNK: ChunkLimits = { files: 25, bytes: 25 * MEGABYTE };

type SizeOf<T> = (item: T) => number;

function totalSize<T>(items: readonly T[], sizeOf: SizeOf<T>): number {
  return items.reduce((sum, item) => sum + sizeOf(item), 0);
}

export function packGroups<T>(groups: readonly (readonly T[])[], sizeOf: SizeOf<T>, limits: ChunkLimits): T[][] {
  const chunks: T[][] = [];
  let current: T[] = [];
  let bytes = 0;
  const room = (files: number, size: number) => current.length + files <= limits.files && bytes + size <= limits.bytes;
  const close = () => {
    if (current.length > 0) chunks.push(current);
    current = [];
    bytes = 0;
  };
  for (const group of groups) {
    const groupBytes = totalSize(group, sizeOf);
    const fitsAlone = group.length <= limits.files && groupBytes <= limits.bytes;
    if (fitsAlone && !room(group.length, groupBytes)) close();
    for (const item of group) {
      const size = sizeOf(item);
      if (current.length > 0 && !room(1, size)) close();
      current.push(item);
      bytes += size;
    }
  }
  close();
  return chunks;
}

export function chunked<T>(items: readonly T[], sizeOf: SizeOf<T>, limits: ChunkLimits): T[][] {
  return packGroups([items], sizeOf, limits);
}

function planKey(entry: UploadEntry): string {
  return [entry.serviceDate, entry.providerId, entry.placeCode].join("|");
}

export function uploadChunks(entries: readonly UploadEntry[]): UploadEntry[][] {
  const groups = new Map<string, UploadEntry[]>();
  for (const entry of entries) {
    const key = planKey(entry);
    const group = groups.get(key);
    if (group) group.push(entry);
    else groups.set(key, [entry]);
  }
  const ordered = [...groups.keys()].sort().map((key) => groups.get(key) ?? []);
  return packGroups(ordered, (entry) => entry.file.size, UPLOAD_CHUNK);
}
