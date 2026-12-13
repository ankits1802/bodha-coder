"use client";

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
  send: (projectId: string) => Promise<boolean>;
}

export function useProjectUpload(references: References, maxFileMb: number, scope: ProjectScope, codes: readonly string[] | null): ProjectUpload {
  const files = useUploadEntries(references, maxFileMb, scope);
  const sending = useUploadSending(files.removeSent, files.refuse);
  const scoped = sendable(files.entries, codes);

  async function send(projectId: string): Promise<boolean> {
    const outcome = await sending.send(VISIT_TYPES[0], scoped, projectId);
    return outcome.complete;
  }

  return {
    files,
    sending,
    scoped,
    attention: toCheck(scoped),
    count: includedEntries(scoped).length,
    canStart: canStartUpload(scoped) && files.reading === 0,
    send,
  };
}
