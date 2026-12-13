"use client";

import { useEffect, useRef, useState } from "react";
import type { FilePreview } from "@/lib/api/types";
import { previewFiles } from "@/lib/api/uploads";
import { isNoteFile } from "@/lib/noteFiles";
import { reportWorking } from "@/lib/session/idle";
import { previewInChunks, type PageOneOutcome } from "./previewChunks";
import { withCodeSetGap } from "./uploadCodeSets";
import { startingEntry, withBatchDefaults } from "./uploadDefaults";
import { afterPageOne, confirmed, edited, pinnedProvider, placed } from "./uploadEdits";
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
import { refusedEntry, refusedForSize } from "./uploadLimits";
import { chosenPayer, providerPayer } from "./uploadPayers";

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
  refuse: (id: string, reason: string) => void;
  reset: () => void;
}

function confirmedAll(entries: UploadEntry[]): UploadEntry[] {
  const included = new Set(includedEntries(entries));
  return entries.map((entry) => (included.has(entry) && needsConfirm(entry) ? confirmed(entry) : entry));
}

export interface ProjectScope {
  id: string | null;
  providerId: string;
}

function pageOneOf(project: ProjectScope | null): (files: File[]) => Promise<FilePreview[]> {
  const projectId = project?.id;
  return projectId ? (files) => previewFiles(files, projectId) : previewFiles;
}

interface EntryScope {
  references: References;
  project: ProjectScope | null;
}

function inProject(entry: UploadEntry, project: ProjectScope): UploadEntry {
  const pinned = pinnedProvider(entry, project.providerId);
  return project.id ? pinned : { ...pinned, sameVisits: [], serverDuplicate: false };
}

function scoped(entries: UploadEntry[], project: ProjectScope | null): UploadEntry[] {
  return project ? entries.map((entry) => inProject(entry, project)) : entries;
}

function movedTo(entry: UploadEntry, providerId: string, references: References): UploadEntry {
  if (entry.pageOne !== "reading") return placed(entry, { providerId }, references);
  return { ...pinnedProvider(entry, providerId), ...providerPayer(entry, providerId, references) };
}

export function useUploadEntries(references: References, maxFileMb: number, project: ProjectScope | null = null): UploadEntries {
  const [entries, setEntries] = useState<UploadEntry[]>([]);
  const [skipped, setSkipped] = useState<string[]>([]);
  const [pinnedTo, setPinnedTo] = useState(project?.providerId ?? null);
  const sequence = useRef(0);
  const scope = useRef<EntryScope>({ references, project });

  useEffect(() => {
    scope.current = { references, project };
  });

  if (project && project.providerId !== pinnedTo) {
    setPinnedTo(project.providerId);
    setEntries((current) => current.map((entry) => movedTo(entry, project.providerId, references)));
  }

  function pageOneRead(ids: Map<File, string>, files: File[], outcome: PageOneOutcome): void {
    const read = files.map((file) => ids.get(file) ?? "");
    const now = scope.current;
    reportWorking();
    setEntries((current) => withBatchDefaults(scoped(afterPageOne(current, read, outcome, now.references), now.project), now.references));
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
    await previewInChunks(sendable, pageOneOf(project), (chunk, outcome) => pageOneRead(ids, chunk, outcome));
  }

  function edit(id: string, change: (entry: UploadEntry) => UploadEntry): void {
    setEntries((current) => current.map((entry) => (entry.id === id ? change(entry) : entry)));
  }

  function reset(): void {
    setEntries([]);
    setSkipped([]);
  }

  return {
    entries: entries.map((entry) => withCodeSetGap(entry, references.codeSets)),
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
    refuse: (id, reason) => edit(id, (entry) => refusedEntry(entry, reason)),
    reset,
  };
}
