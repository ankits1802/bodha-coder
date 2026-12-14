import type { HTMLAttributes, ReactNode } from "react";

export type PanelInset = "none" | "card" | "statement";

interface PanelProps extends HTMLAttributes<HTMLElement> {
  as?: "section" | "div" | "article" | "nav" | "aside";
  inset?: PanelInset;
  children: ReactNode;
}

const INSETS: Record<PanelInset, string> = {
  none: "",
  card: "px-inset py-4.5",
  statement: "px-7 py-9",
};

export function Panel({ as: Tag = "section", inset = "none", className = "", children, ...rest }: PanelProps) {
  return (
    <Tag className={`overflow-hidden rounded-panel bg-surface shadow-panel ${INSETS[inset]} ${className}`} {...rest}>
      {children}
    </Tag>
  );
}

interface PanelHeaderProps {
  title: ReactNode;
  actions?: ReactNode;
  level?: "h2" | "h3";
}

export function PanelHeader({ title, actions, level: Heading = "h2" }: PanelHeaderProps) {
  return (
    <div className="flex flex-wrap items-center justify-between gap-3 px-inset pt-4 pb-3">
      <Heading className="m-0 font-sans text-headline font-semibold tracking-headline">{title}</Heading>
      {actions ? <div className="flex flex-wrap items-center gap-2">{actions}</div> : null}
    </div>
  );
}
