"use client";

import { useState } from "react";
import { useAction } from "@/hooks/useAction";
import { useRemote } from "@/hooks/useRemote";
import { useWhileReading } from "@/hooks/useWhileReading";
import { getSources, holdFile } from "@/lib/api/sources";
import type { SourceDetail, SourceRow } from "@/lib/api/types";
import type { UploadEntry } from "../uploadEntries";
import type { UploadEntries } from "../useUploadEntries";

type ProjectOf = () => Promise<{ id: string | null } | null>;

export interface FileSplit {
  open: string | null;
  changing: boolean;
  edited: boolean;
  waiting: SourceRow[];
  listFailed: boolean;
  pending: boolean;
  error: string | null;
  split: (id: string) => void;
  show: (sourceId: string) => void;
  change: (sourceId: string) => void;
  edit: (edited: boolean) => void;
  ready: (source: SourceDetail) => void;
  close: () => void;
  reload: () => void;
}

const NO_PROJECT: ProjectOf = async () => ({ id: null });

function sourcesIn(entries: readonly UploadEntry[]): Set<string> {
  return new Set(entries.flatMap((entry) => (entry.part ? [entry.part.sourceId] : [])));
}

export function useFileSplit(files: UploadEntries, listed: string | null, projectOf: ProjectOf = NO_PROJECT): FileSplit {
  const [open, setOpen] = useState<string | null>(null);
  const [changing, setChanging] = useState(false);
  const [edited, setEdited] = useState(false);
  const sources = useRemote(`sources:${listed ?? ""}`, () => getSources(listed));
  const hold = useAction(async (entry: UploadEntry) => {
    const project = await projectOf();
    return project ? holdFile(entry.file, project.id) : null;
  });
  const rows = sources.state.status === "success" ? sources.state.data : [];
  useWhileReading(open === null && rows.some((row) => row.state === "reading" || row.state === "splitting"), sources.reload);

  async function split(id: string): Promise<void> {
    const entry = files.entries.find((item) => item.id === id);
    const held = entry ? await hold.run(entry) : null;
    if (!held?.ok || !held.value) return;
    files.remove(id);
    show(held.value.id);
  }

  function show(sourceId: string, change = false): void {
    files.forgetRemoved(sourceId);
    setChanging(change);
    setOpen(sourceId);
  }

  function close(): void {
    setOpen(null);
    sources.reload();
  }

  const inTable = sourcesIn(files.entries);
  return {
    open,
    changing,
    edited,
    waiting: rows.filter((row) => !inTable.has(row.id)),
    listFailed: sources.state.status === "error",
    pending: hold.pending,
    error: hold.error,
    split: (id) => void split(id),
    show: (id) => show(id),
    change: (id) => show(id, true),
    edit: setEdited,
    ready: (source) => {
      void files.addParts(source);
      close();
    },
    close,
    reload: sources.reload,
  };
}
