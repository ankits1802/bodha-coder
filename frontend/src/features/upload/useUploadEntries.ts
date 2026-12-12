"use client";

import { useRef, useState } from "react";
import { previewFiles } from "@/lib/api/uploads";
import { isNoteFile } from "@/lib/noteFiles";
import { reportWorking } from "@/lib/session/idle";
import { previewInChunks, type PageOneOutcome } from "./previewChunks";
import { startingEntry, withBatchDefaults } from "./uploadDefaults";
import { afterPageOne, confirmed, edited, placed } from "./uploadEdits";
import {
  countOnPageOne,
  includedEntries,
  needsConfirm,
  withDuplicates,
  type EntryEdit,
  type Placement,
  type References,
  type UploadEntry,
} from "./uploadEntries";
import { refusedForSize } from "./uploadLimits";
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

export function useUploadEntries(references: References, maxFileMb: number): UploadEntries {
  const [entries, setEntries] = useState<UploadEntry[]>([]);
  const [skipped, setSkipped] = useState<string[]>([]);
  const sequence = useRef(0);

  function pageOneRead(ids: Map<File, string>, files: File[], outcome: PageOneOutcome): void {
    const read = files.map((file) => ids.get(file) ?? "");
    reportWorking();
    setEntries((current) => withBatchDefaults(afterPageOne(current, read, outcome, references), references));
  }

  async function addFiles(files: File[]): Promise<void> {
    const notes = files.filter(isNoteFile);
    setSkipped(files.filter((file) => !isNoteFile(file)).map((file) => file.name));
    if (notes.length === 0) return;
    const added = notes.map((file) => {
      sequence.current += 1;
      return refusedForSize(startingEntry(file, `file-${sequence.current}`, references), maxFileMb);
    });
    const ids = new Map(added.map((entry) => [entry.file, entry.id]));
    const sendable = added.filter((entry) => entry.pageOne !== "refused").map((entry) => entry.file);
    setEntries((current) => withDuplicates([...current, ...added]));
    if (sendable.length === 0) return;
    await previewInChunks(sendable, previewFiles, (chunk, outcome) => pageOneRead(ids, chunk, outcome));
  }

  function edit(id: string, change: (entry: UploadEntry) => UploadEntry): void {
    setEntries((current) => current.map((entry) => (entry.id === id ? change(entry) : entry)));
  }

  function reset(): void {
    setEntries([]);
    setSkipped([]);
  }

  return {
    entries,
    skipped,
    reading: countOnPageOne(entries, "reading"),
    unread: countOnPageOne(entries, "unread"),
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
