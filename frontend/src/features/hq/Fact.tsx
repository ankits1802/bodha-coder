import type { ReactNode } from "react";

export function Fact({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="flex flex-col gap-1 border-b border-hairline px-4.5 py-3.5 last:border-b-0 sm:flex-row sm:gap-6">
      <dt className="text-subhead text-secondary sm:w-44 sm:flex-none">{label}</dt>
      <dd className="m-0 min-w-0">{children}</dd>
    </div>
  );
}
