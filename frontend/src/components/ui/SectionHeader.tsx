import type { ReactNode } from "react";

interface SectionHeaderProps {
  id?: string;
  title: ReactNode;
  actions?: ReactNode;
}

export function SectionHeader({ id, title, actions }: SectionHeaderProps) {
  return (
    <div className="flex flex-wrap items-center justify-between gap-x-3 gap-y-2">
      <h2 id={id} className="m-0 text-title3 font-semibold tracking-headline">
        {title}
      </h2>
      {actions ? <div className="flex flex-wrap items-center gap-2.5">{actions}</div> : null}
    </div>
  );
}
