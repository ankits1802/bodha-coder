"use client";

import { useEffect } from "react";
import { ProgressBar } from "@/components/ui/ProgressBar";
import { UPLOAD_TEXT } from "../strings";
import type { SendProgress } from "../useUploadSending";

function holdThePage(event: BeforeUnloadEvent): void {
  event.preventDefault();
}

export function UploadProgress({ progress }: { progress: SendProgress }) {
  const words = UPLOAD_TEXT.sending;
  useEffect(() => {
    window.addEventListener("beforeunload", holdThePage);
    return () => window.removeEventListener("beforeunload", holdThePage);
  }, []);
  return (
    <section aria-label={words.title} className="flex flex-col gap-3 rounded-panel bg-surface p-5 shadow-panel">
      <span className="flex flex-wrap items-baseline justify-between gap-3">
        <span className="text-headline font-semibold">{words.title}</span>
        <span className="text-secondary tabular-nums">{words.progress(progress.sent, progress.total)}</span>
      </span>
      <ProgressBar label={words.progressLabel} value={progress.sent} max={progress.total} />
    </section>
  );
}
