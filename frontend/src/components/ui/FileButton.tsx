"use client";

import { useRef } from "react";
import { Button } from "./Button";
import type { ButtonSize, ButtonVariant } from "./buttonStyles";

interface FileButtonProps {
  label: string;
  accept: string;
  onFiles: (files: File[]) => void;
  multiple?: boolean;
  pending?: boolean;
  variant?: ButtonVariant;
  size?: ButtonSize;
}

export function FileButton({ label, accept, onFiles, multiple = false, pending = false, variant = "secondary", size = "md" }: FileButtonProps) {
  const input = useRef<HTMLInputElement>(null);
  return (
    <>
      <input
        ref={input}
        type="file"
        accept={accept}
        multiple={multiple}
        tabIndex={-1}
        aria-hidden="true"
        className="hidden"
        onChange={(event) => {
          onFiles(Array.from(event.target.files ?? []));
          event.target.value = "";
        }}
      />
      <Button variant={variant} size={size} pending={pending} onClick={() => input.current?.click()}>
        {label}
      </Button>
    </>
  );
}
