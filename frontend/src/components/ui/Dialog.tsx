"use client";

import { useId, type ReactNode } from "react";
import { useKeyboardInset } from "./useKeyboardInset";
import { useModalDialog } from "./useModalDialog";

interface DialogProps {
  open: boolean;
  onClose: () => void;
  title: ReactNode;
  description?: ReactNode;
  footer?: ReactNode;
  size?: "md" | "lg";
  children: ReactNode;
}

const PHONE_SHEET = "max-sm:mx-0 max-sm:mt-auto max-sm:mb-(--keyboard,0px) max-sm:w-full max-sm:max-w-none max-sm:rounded-b-none";

const SIZES = { md: "max-w-120", lg: "max-w-170" } as const;

export function Dialog({ open, onClose, title, description, footer, size = "md", children }: DialogProps) {
  const ref = useModalDialog(open);
  const titleId = useId();
  useKeyboardInset(ref, open);

  return (
    <dialog
      ref={ref}
      aria-labelledby={titleId}
      onClose={onClose}
      className={`m-auto w-[calc(100%-2rem)] ${SIZES[size]} ${PHONE_SHEET} max-h-none overflow-hidden rounded-float bg-muted-panel p-0 text-label shadow-dialog backdrop:bg-scrim`}
    >
      {open ? (
        <div className="flex max-h-[calc(100dvh-2rem-var(--keyboard,0px))] flex-col">
          <div className="flex-none px-5 pt-6 pb-2 sm:px-7">
            <h2 id={titleId} className="m-0 text-title2 font-bold tracking-headline">
              {title}
            </h2>
            {description ? <p className="mt-0.5 text-secondary">{description}</p> : null}
          </div>
          <div className="flex min-h-0 flex-1 flex-col gap-5.5 overflow-y-auto px-5 pt-4 pb-6 sm:px-7">
            {children}
          </div>
          {footer ? (
            <div className="flex flex-none flex-wrap items-center justify-end gap-2 border-t border-separator bg-surface px-5 pt-3.5 pb-[max(0.875rem,var(--spacing-home))]">
              {footer}
            </div>
          ) : null}
        </div>
      ) : null}
    </dialog>
  );
}
