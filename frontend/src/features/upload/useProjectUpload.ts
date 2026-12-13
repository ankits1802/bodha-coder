"use client";

import { useRef, useState } from "react";
import { VISIT_TYPES } from "@/lib/labels";
import { sendable, toCheck } from "./projectFolders";
import { canStartUpload, includedEntries, type References, type UploadEntry } from "./uploadEntries";
import { useUploadEntries, type ProjectScope, type UploadEntries } from "./useUploadEntries";
import { useUploadSending, type UploadSending } from "./useUploadSending";

export interface ProjectUpload {
  files: UploadEntries;
  sending: UploadSending;
  scoped: UploadEntry[];
  attention: UploadEntry[];
  count: number;
  canStart: boolean;
  starting: boolean;
  start: (projectOf: () => Promise<string | null>) => Promise<string | null>;
}

export function useProjectUpload(references: References, maxFileMb: number, scope: ProjectScope, codes: readonly string[] | null): ProjectUpload {
  const files = useUploadEntries(references, maxFileMb, scope);
  const sending = useUploadSending(files.removeSent, files.refuse);
  const [starting, setStarting] = useState(false);
  const running = useRef(false);
  const scoped = sendable(files.entries, codes);

  async function sent(projectId: string | null): Promise<string | null> {
    if (!projectId) return null;
    const outcome = await sending.send(VISIT_TYPES[0], scoped, projectId);
    return outcome.complete ? projectId : null;
  }

  async function start(projectOf: () => Promise<string | null>): Promise<string | null> {
    if (running.current) return null;
    running.current = true;
    setStarting(true);
    try {
      return await sent(await projectOf());
    } finally {
      running.current = false;
      setStarting(false);
    }
  }

  return {
    files,
    sending,
    scoped,
    attention: toCheck(files.entries, codes),
    count: includedEntries(scoped).length,
    canStart: canStartUpload(scoped) && files.reading === 0,
    starting,
    start,
  };
}
