import type { ReactNode } from "react";

export type StatusTone = "ok" | "warn" | "bad" | "low" | "dark" | "neutral";

const DOTS: Record<StatusTone, string> = {
  ok: "bg-ok",
  warn: "bg-warn",
  bad: "bg-bad",
  low: "bg-low",
  dark: "bg-inverse",
  neutral: "bg-neutral",
};

export function ToneDot({ tone }: { tone: StatusTone }) {
  return <span aria-hidden="true" className={`size-2 flex-none rounded-full ${DOTS[tone]}`} />;
}

export type StatusSize = "list" | "cell";

const SIZES: Record<StatusSize, string> = { list: "text-subhead", cell: "text-body" };

interface StatusDotProps {
  tone: StatusTone;
  size?: StatusSize;
  children: ReactNode;
  className?: string;
}

export function StatusDot({ tone, size = "list", children, className = "" }: StatusDotProps) {
  return (
    <span className={`inline-flex items-center gap-1.75 ${SIZES[size]} whitespace-nowrap text-label-soft ${className}`}>
      <ToneDot tone={tone} />
      {children}
    </span>
  );
}
