import type { ReactNode } from "react";

export function ReviewSection({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="flex flex-col gap-2">
      <h4 className="m-0 font-sans text-caption font-semibold text-secondary">{title}</h4>
      {children}
    </section>
  );
}
