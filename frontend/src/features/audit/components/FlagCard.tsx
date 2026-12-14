import type { ReactNode } from "react";
import { Disclosure } from "@/components/ui/Disclosure";
import { StatusDot, type StatusTone } from "@/components/ui/StatusDot";

interface FlagCardProps {
  title: string;
  tone: StatusTone;
  value: string;
  facts: string;
  children: ReactNode | null;
}

function Summary({ title, tone, value, facts }: Omit<FlagCardProps, "children">) {
  return (
    <span className="flex min-w-0 flex-1 flex-col gap-1.5 py-2">
      <StatusDot tone={tone} className="font-semibold text-label">
        {title}
      </StatusDot>{" "}
      <span className="text-stat font-semibold tracking-title tabular-nums">{value}</span>{" "}
      <span className="text-subhead text-secondary">{facts}</span>
    </span>
  );
}

export function FlagCard({ children, ...summary }: FlagCardProps) {
  if (children === null) {
    return (
      <div className="flex rounded-panel bg-surface px-inset py-4.5 shadow-panel">
        <Summary {...summary} />
      </div>
    );
  }
  return (
    <div className="rounded-panel bg-surface px-inset py-2 shadow-panel">
      <Disclosure className="border-t-transparent" title={<Summary {...summary} />}>
        {children}
      </Disclosure>
    </div>
  );
}
