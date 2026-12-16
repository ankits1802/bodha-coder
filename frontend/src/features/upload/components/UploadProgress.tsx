"use client";

import { useLeaveGuard } from "@/components/shared/leave-guard/useLeaveGuard";
import { ProgressBar } from "@/components/ui/ProgressBar";
import { UPLOAD_TEXT } from "../strings";
import { useFocusWhen } from "../useFocusWhen";
import type { SendProgress } from "../useUploadSending";

export function UploadProgress({ progress }: { progress: SendProgress }) {
  const words = UPLOAD_TEXT.sending;
  const heading = useFocusWhen<HTMLHeadingElement>(true);
  useLeaveGuard(words.leave);
  return (
    <section aria-label={words.title} className="flex flex-col gap-3 rounded-panel bg-surface p-5 shadow-panel">
      <div className="flex flex-wrap items-baseline justify-between gap-3">
        <h2 ref={heading} tabIndex={-1} className="text-headline font-semibold outline-none">
          {words.title}
        </h2>
        <span className="text-secondary tabular-nums">{words.progress(progress.sent, progress.total)}</span>
      </div>
      <ProgressBar label={words.progressLabel} value={progress.sent} max={progress.total} />
    </section>
  );
}
