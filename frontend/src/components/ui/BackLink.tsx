import Link from "next/link";
import type { ReactNode } from "react";
import { Chevron } from "./Chevron";

export function BackLink({ href, children }: { href: string; children: ReactNode }) {
  return (
    <Link href={href} className="inline-flex min-h-6 items-center gap-1.5 rounded-control text-callout text-secondary hover:text-label">
      <Chevron direction="left" className="flex-none" />
      {children}
    </Link>
  );
}
