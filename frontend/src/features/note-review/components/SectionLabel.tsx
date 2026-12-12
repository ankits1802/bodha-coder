import type { ReactNode } from "react";

interface SectionLabelProps {
  id?: string;
  as?: "h2" | "h3" | "p";
  children: ReactNode;
}

export function SectionLabel({ id, as: Heading = "h3", children }: SectionLabelProps) {
  return (
    <Heading id={id} className="m-0 font-sans text-caption font-semibold tracking-[0.06em] text-secondary uppercase">
      {children}
    </Heading>
  );
}
