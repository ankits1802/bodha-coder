"use client";

import { useRef, useState } from "react";
import type { FilePreview } from "@/lib/api/types";
import { previewFiles } from "@/lib/api/uploads";
import { isNoteFile } from "@/lib/noteFiles";
import { previewInChunks } from "./previewChunks";
import { startingEntry, withBatchDefaults } from "./uploadDefaults";
import { applyPreview, confirmed, edited, placed } from "./uploadEdits";
import { includedEntries, needsConfirm, withDuplicates, type EntryEdit, type Placement, type References, type UploadEntry } from "./uploadEntries";
import { chosenPayer } from "./uploadPayers";

export interface UploadEntries {
  entries: UploadEntry[];
  skipped: string[];
  reading: number;
  unread: number;
  addFiles: (files: File[]) => Promise<void>;
  update: (id: string, change: EntryEdit) => void;
  place: (id: string, change: Partial<Placement>) => void;
  placeAll: (change: Partial<Placement>) => void;
  choosePayer: (id: string, payerId: string) => void;
  choosePayerAll: (payerId: string) => void;
  confirm: (id: string) => void;
  confirmAll: () => void;
  remove: (id: string) => void;
  removeSent: (ids: Set<string>) => void;
  reset: () => void;
}

function confirmedAll(entries: UploadEntry[]): UploadEntry[] {
  const included = new Set(includedEntries(entries));
  return entries.map((entry) => (included.has(entry) && needsConfirm(entry) ? confirmed(entry) : entry));
}

export function useUploadEntries(references: References): UploadEntries {
  const [entries, setEntries] = useState<UploadEntry[]>([]);
  const [skipped, setSkipped] = useState<string[]>([]);
  const [reading, setReading] = useState(0);
  const [unread, setUnread] = useState(0);
  const sequence = useRef(0);

  function pageOneRead(ids: Map<File, string>, files: File[], previews: FilePreview[] | null): void {
    setReading((count) => count - files.length);
    if (!previews) {
      setUnread((count) => count + files.length);
      return;
    }
    const read = files.map((file) => ids.get(file) ?? "");
    setEntries((current) => withBatchDefaults(applyPreview(current, read, previews, references), references));
  }

  async function addFiles(files: File[]): Promise<void> {
    const notes = files.filter(isNoteFile);
    setSkipped(files.filter((file) => !isNoteFile(file)).map((file) => file.name));
    if (notes.length === 0) return;
    const added = notes.map((file) => {
      sequence.current += 1;
      return startingEntry(file, `file-${sequence.current}`, references);
    });
    const ids = new Map(added.map((entry) => [entry.file, entry.id]));
    setEntries((current) => withDuplicates([...current, ...added]));
    setReading((count) => count + notes.length);
    await previewInChunks(notes, previewFiles, (chunk, previews) => pageOneRead(ids, chunk, previews));
  }

  function edit(id: string, change: (entry: UploadEntry) => UploadEntry): void {
    setEntries((current) => current.map((entry) => (entry.id === id ? change(entry) : entry)));
  }

  function reset(): void {
    setEntries([]);
    setSkipped([]);
    setUnread(0);
  }

  return {
    entries,
    skipped,
    reading,
    unread,
    addFiles,
    update: (id, change) => edit(id, (entry) => edited(entry, change)),
    place: (id, change) => edit(id, (entry) => placed(entry, change, references)),
    placeAll: (change) => setEntries((current) => current.map((entry) => placed(entry, change, references))),
    choosePayer: (id, payerId) => edit(id, (entry) => chosenPayer(entry, payerId)),
    choosePayerAll: (payerId) => setEntries((current) => current.map((entry) => chosenPayer(entry, payerId))),
    confirm: (id) => edit(id, confirmed),
    confirmAll: () => setEntries(confirmedAll),
    remove: (id) => setEntries((current) => withDuplicates(current.filter((entry) => entry.id !== id))),
    removeSent: (ids) => setEntries((current) => current.filter((entry) => !ids.has(entry.id))),
    reset,
  };
}
