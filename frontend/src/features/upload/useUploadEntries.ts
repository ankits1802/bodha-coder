"use client";

import { useEffect, useRef, useState } from "react";
import { previewParts } from "@/lib/api/sources";
import type { SourceDetail } from "@/lib/api/types";
import { previewFiles } from "@/lib/api/uploads";
import { isNoteFile } from "@/lib/noteFiles";
import { reportWorking } from "@/lib/session/idle";
import { previewInChunks, type PageOneOutcome, type ReadPageOne } from "./previewChunks";
import { openParts } from "./split/partEntries";
import { useRemovedParts } from "./split/useRemovedParts";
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
  removedParts: UploadEntry[];
  skipped: string[];
  reading: number;
  unread: number;
  addFiles: (files: File[]) => Promise<void>;
  addParts: (source: SourceDetail) => Promise<void>;
  update: (id: string, change: EntryEdit) => void;
  place: (id: string, change: Partial<Placement>) => void;
  placeAll: (change: Partial<Placement>) => void;
  choosePayer: (id: string, payerId: string) => void;
  choosePayerAll: (payerId: string) => void;
  confirm: (id: string) => void;
  confirmAll: () => void;
  remove: (id: string) => void;
  forgetRemoved: (sourceId: string) => void;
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

function pageOneOf(project: ProjectScope | null): ReadPageOne {
  const projectId = project?.id ?? undefined;
  return (files, signal) => previewFiles(files, projectId, signal);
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
  const reads = useRef<AbortController | null>(null);
  const removed = useRef(new Set<string>());
  const removedParts = useRemovedParts();

  useEffect(() => {
    scope.current = { references, project };
  });

  useEffect(
    () => () => {
      reads.current?.abort();
      reads.current = null;
    },
    [],
  );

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
    await readAdded(added, pageOneOf(project));
  }

  async function addParts(source: SourceDetail): Promise<void> {
    const listed = new Set(entries.map((entry) => entry.part?.id));
    const fresh = openParts(source).filter(({ part }) => !listed.has(part.id));
    if (fresh.length === 0) return;
    const partIds = new Map(fresh.map(({ file, part }) => [file, part.id]));
    const added = fresh.map(({ file, part }) => {
      sequence.current += 1;
      return { ...startingEntry(file, `file-${sequence.current}`, references), part };
    });
    await readAdded(added, (files, signal) => previewParts(source.id, files.map((file) => partIds.get(file) ?? ""), signal));
  }

  async function readAdded(added: UploadEntry[], read: ReadPageOne): Promise<void> {
    const ids = new Map(added.map((entry) => [entry.file, entry.id]));
    const sendable = added.filter((entry) => entry.pageOne !== "refused").map((entry) => entry.file);
    setEntries((current) => withDuplicates([...current, ...added]));
    if (sendable.length === 0) return;
    reads.current ??= new AbortController();
    const keeps = (file: File) => !removed.current.has(ids.get(file) ?? "");
    await previewInChunks(sendable, read, (chunk, outcome) => pageOneRead(ids, chunk, outcome), { signal: reads.current.signal, keeps });
  }

  function edit(id: string, change: (entry: UploadEntry) => UploadEntry): void {
    setEntries((current) => current.map((entry) => (entry.id === id ? change(entry) : entry)));
  }

  function reset(): void {
    reads.current?.abort();
    reads.current = null;
    setEntries([]);
    removedParts.clear();
    setSkipped([]);
  }

  function remove(id: string): void {
    removed.current.add(id);
    const gone = entries.find((entry) => entry.id === id);
    if (gone) removedParts.add(gone, entries);
    setEntries((current) => withDuplicates(current.filter((entry) => entry.id !== id)));
  }

  return {
    entries: entries.map((entry) => withCodeSetGap(entry, references.codeSets)),
    removedParts: removedParts.parts,
    skipped,
    reading: countOnPageOne(entries, "reading"),
    unread: countOnPageOne(entries, "unread"),
    addFiles,
    addParts,
    update: (id, change) => edit(id, (entry) => edited(entry, change)),
    place: (id, change) => edit(id, (entry) => placed(entry, change, references)),
    placeAll: (change) => setEntries((current) => current.map((entry) => placed(entry, change, references))),
    choosePayer: (id, payerId) => edit(id, (entry) => chosenPayer(entry, payerId)),
    choosePayerAll: (payerId) => setEntries((current) => current.map((entry) => chosenPayer(entry, payerId))),
    confirm: (id) => edit(id, confirmed),
    confirmAll: () => setEntries(confirmedAll),
    remove,
    forgetRemoved: removedParts.forget,
    removeSent: (ids) => setEntries((current) => current.filter((entry) => !ids.has(entry.id))),
    refuse: (id, reason) => edit(id, (entry) => refusedEntry(entry, reason)),
    reset,
  };
}
