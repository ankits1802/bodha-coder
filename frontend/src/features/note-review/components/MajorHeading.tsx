import type { ReactNode } from "react";

export const MAJOR_HEADING = "m-0 font-display text-title3 font-bold tracking-snug text-heading-accent";

export const MAJOR_SECTION_SCROLL = "scroll-mt-18 lg:scroll-mt-4";

interface MajorHeadingProps {
  id: string;
  as?: "h2" | "h3";
  aside?: ReactNode;
  children: ReactNode;
}

export function MajorHeading({ id, as: Heading = "h2", aside, children }: MajorHeadingProps) {
  return (
    <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
      <Heading id={id} className={MAJOR_HEADING}>
        {children}
      </Heading>
      {aside ? <span className="text-subhead text-secondary">{aside}</span> : null}
    </div>
  );
}

export function SubHeading({ id, as: Heading = "h3", children }: { id?: string; as?: "h3" | "h4"; children: ReactNode }) {
  return (
    <Heading id={id} className="m-0 font-sans text-body-lg font-semibold text-label">
      {children}
    </Heading>
  );
}
