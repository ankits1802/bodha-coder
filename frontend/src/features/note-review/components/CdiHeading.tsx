import type { ReactNode } from "react";

export function CdiHeading({ id, aside, children }: { id: string; aside?: ReactNode; children: ReactNode }) {
  return (
    <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
      <h2 id={id} className="m-0 font-display text-title font-bold tracking-headline text-label">
        {children}
      </h2>
      {aside ? <span className="text-subhead text-secondary">{aside}</span> : null}
    </div>
  );
}
