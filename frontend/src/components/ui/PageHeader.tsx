import type { ReactNode } from "react";

interface PageHeaderProps {
  title: ReactNode;
  subtitle?: ReactNode;
  actions?: ReactNode;
}

export function PageHeader({ title, subtitle, actions }: PageHeaderProps) {
  return (
    <header className="flex flex-wrap items-start justify-between gap-4">
      <div className="min-w-0">
        <h1 className="m-0 text-large-title font-bold tracking-title">{title}</h1>
        {subtitle ? <p className="mt-0.5 mb-0 text-body-lg text-secondary">{subtitle}</p> : null}
      </div>
      {actions ? <div className="flex min-h-(--text-large-title--line-height) flex-wrap items-center gap-2.5">{actions}</div> : null}
    </header>
  );
}
