"use client";

import { useRef, useState } from "react";
import { GoogleWindowError, type PickerSettings } from "@/lib/googleDrive/googlePicker";
import { loadGoogle, type GoogleNamespace } from "@/lib/googleDrive/googleScripts";
import { importFromDrive, type DriveImport } from "./driveImport";
import { UPLOAD_TEXT } from "./strings";

export type DriveRun =
  | { kind: "idle" }
  | { kind: "busy"; done: number; total: number }
  | { kind: "done"; outcome: Omit<DriveImport, "files"> }
  | { kind: "error"; message: string };

export interface GoogleDrive {
  available: boolean;
  run: DriveRun;
  warm: () => void;
  open: () => void;
}

const IDLE: DriveRun = { kind: "idle" };

function problemOf(error: unknown): string {
  return error instanceof GoogleWindowError ? UPLOAD_TEXT.drive.popup : UPLOAD_TEXT.drive.unavailable;
}

export function useGoogleDrive(settings: PickerSettings | null | undefined, onFiles: (files: File[]) => void): GoogleDrive {
  const [run, setRun] = useState<DriveRun>(IDLE);
  const loading = useRef<Promise<GoogleNamespace> | null>(null);

  function warm(): Promise<GoogleNamespace> {
    if (!loading.current) {
      const started = loadGoogle();
      started.catch(() => {
        if (loading.current === started) loading.current = null;
      });
      loading.current = started;
    }
    return loading.current;
  }

  async function fetchFromDrive(chosen: PickerSettings): Promise<void> {
    const before = run;
    setRun({ kind: "busy", done: 0, total: 0 });
    try {
      const outcome = await importFromDrive(await warm(), chosen, (done, total) => setRun({ kind: "busy", done, total }));
      if (!outcome) {
        setRun(before);
        return;
      }
      const { files, ...rest } = outcome;
      if (files.length > 0) onFiles(files);
      setRun({ kind: "done", outcome: rest });
    } catch (error) {
      setRun({ kind: "error", message: problemOf(error) });
    }
  }

  return {
    available: Boolean(settings),
    run,
    warm: () => {
      if (settings) void warm().catch(() => undefined);
    },
    open: () => {
      if (settings && run.kind !== "busy") void fetchFromDrive(settings);
    },
  };
}
