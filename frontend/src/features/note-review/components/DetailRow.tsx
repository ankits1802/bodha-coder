"use client";

import type { ReactNode } from "react";
import { Disclosure } from "@/components/ui/Disclosure";
import { StatusDot } from "@/components/ui/StatusDot";
import { useSection } from "../openSections";
import { REVIEW_TEXT } from "../strings";

interface DetailRowProps {
  id: string;
  title: ReactNode;
  aside?: ReactNode;
  needsDecision?: boolean;
  defaultOpen?: boolean;
  actions?: ReactNode;
  heading?: "h3" | "h4";
  children: ReactNode;
}

export function DetailRow({ id, title, aside, needsDecision = false, defaultOpen = false, actions, heading = "h3", children }: DetailRowProps) {
  const [open, setOpen] = useSection(id, needsDecision || defaultOpen);
  const shown = needsDecision ? (
    <>
      <StatusDot tone="warn">{REVIEW_TEXT.details.needsDecision}</StatusDot>
      {aside ? (
        <>
          {" "}
          <span className="ml-1.5">{aside}</span>
        </>
      ) : null}
    </>
  ) : (
    aside
  );
  return (
    <Disclosure open={open} onOpenChange={setOpen} title={title} aside={shown} actions={actions} heading={heading}>
      {children}
    </Disclosure>
  );
}
