import type { ReactNode } from "react";
import { ButtonLink } from "@/components/ui/ButtonLink";
import { SHARED_TEXT } from "./strings";

export type AuthWidth = "form" | "record";

interface AuthFrameProps {
  width?: AuthWidth;
  children: ReactNode;
}

const WIDTHS: Record<AuthWidth, string> = { form: "max-w-90", record: "max-w-160" };

export function AuthFrame({ width = "form", children }: AuthFrameProps) {
  const Brand = width === "form" ? "h1" : "p";
  return (
    <main className="flex min-h-screen justify-center bg-surface px-4 pt-16 pb-12 sm:pt-[12vh]">
      <div className={`flex w-full ${WIDTHS[width]} flex-col gap-10`}>
        <div className="flex flex-col gap-2 text-center">
          <Brand className="m-0 font-display text-hero-sm font-bold tracking-title">{SHARED_TEXT.brand}</Brand>
          <p className="m-0 text-headline text-secondary tracking-snug">{SHARED_TEXT.tagline}</p>
        </div>
        {children}
      </div>
    </main>
  );
}

export function AuthTitle({ level: Heading = "h2", children }: { level?: "h1" | "h2"; children: ReactNode }) {
  return <Heading className="m-0 text-center font-sans text-headline font-semibold tracking-snug">{children}</Heading>;
}

interface ExpiredLinkProps {
  action?: { href: string; label: string };
}

export function ExpiredLink({ action }: ExpiredLinkProps) {
  return (
    <div role="alert" className="flex flex-col items-center gap-4 py-6 text-center">
      <p className="m-0 flex items-center gap-2 text-body-lg text-label">
        <span aria-hidden="true" className="size-2 flex-none rounded-full bg-bad" />
        {SHARED_TEXT.expiredLink}
      </p>
      {action ? (
        <ButtonLink href={action.href} size="sm">
          {action.label}
        </ButtonLink>
      ) : null}
    </div>
  );
}
