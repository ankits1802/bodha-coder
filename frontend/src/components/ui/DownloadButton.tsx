"use client";

import { useAction } from "@/hooks/useAction";
import type { DownloadedFile } from "@/lib/api/client";
import { saveFile } from "@/lib/download";
import { Button } from "./Button";
import type { ButtonSize, ButtonVariant } from "./buttonStyles";
import { StatusDot } from "./StatusDot";

interface DownloadButtonProps {
  label: string;
  fileName: string;
  download: () => Promise<DownloadedFile>;
  size?: ButtonSize;
  variant?: ButtonVariant;
  ariaLabel?: string;
  disabled?: boolean;
}

export function DownloadButton({ label, fileName, download, size = "md", variant, ariaLabel, disabled = false }: DownloadButtonProps) {
  const action = useAction(download);

  async function save(): Promise<void> {
    const outcome = await action.run();
    if (outcome.ok) saveFile(outcome.value.blob, outcome.value.fileName ?? fileName);
  }

  return (
    <span className="inline-flex flex-wrap items-center gap-2">
      <Button size={size} variant={variant} onClick={() => void save()} pending={action.pending} disabled={disabled} aria-label={ariaLabel}>
        {label}
      </Button>
      {action.error ? (
        <span role="alert">
          <StatusDot tone="bad">{action.error}</StatusDot>
        </span>
      ) : null}
    </span>
  );
}
