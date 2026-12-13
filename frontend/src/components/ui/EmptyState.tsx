import type { ReactNode } from "react";

export type EmptyStateSize = "md" | "sm";

interface EmptyStateProps {
  title: ReactNode;
  action?: ReactNode;
  size?: EmptyStateSize;
}

const SIZES: Record<EmptyStateSize, string> = {
  md: "gap-3 px-6 py-12 text-body-lg",
  sm: "gap-2 px-4 py-6 text-body",
};

export function EmptyState({ title, action, size = "md" }: EmptyStateProps) {
  return (
    <div className={`flex flex-col items-center justify-center text-center ${SIZES[size]}`}>
      <p className="m-0 text-secondary">{title}</p>
      {action}
    </div>
  );
}
