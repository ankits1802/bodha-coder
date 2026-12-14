import Link from "next/link";
import type { ComponentProps, ReactNode } from "react";
import { Chevron } from "./Chevron";
import { spaced } from "./spaced";

interface LinkRowProps extends Omit<ComponentProps<typeof Link>, "className" | "children"> {
  className?: string;
  children: ReactNode;
}

export function LinkRow({ className = "px-inset py-3.5", children, ...rest }: LinkRowProps) {
  return (
    <Link className={`flex items-center gap-4 hover:bg-row-hover focus-visible:-outline-offset-2 ${className}`} {...rest}>
      <span className="flex min-w-0 flex-1 flex-wrap items-center gap-x-4 gap-y-2">{spaced(children)}</span>
      <Chevron />
    </Link>
  );
}
