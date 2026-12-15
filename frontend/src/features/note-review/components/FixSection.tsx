"use client";

import { useId, useState, type ReactNode } from "react";
import { Disclosure } from "@/components/ui/Disclosure";
import type { FixSection as Section } from "@/lib/api/types";
import { fixSectionId } from "../fixSections";
import { useSection } from "../openSections";
import { REVIEW_TEXT } from "../strings";
import { opensAtOnce, useOpenOnView } from "../useOpenOnView";
import { MAJOR_HEADING, MAJOR_SECTION_SCROLL } from "./MajorHeading";

interface FixSectionProps {
  section: Section;
  aside: ReactNode;
  children: ReactNode;
}

export function FixSection({ section, aside, children }: FixSectionProps) {
  const titleId = useId();
  const [atOnce] = useState(opensAtOnce);
  const [open, setOpen] = useSection(fixSectionId(section), atOnce);
  const [seen, setSeen] = useState(open);
  if (open && !seen) setSeen(true);
  const ref = useOpenOnView<HTMLElement>(!seen, () => {
    setSeen(true);
    setOpen(true);
  });
  return (
    <section ref={ref} aria-labelledby={titleId} className={MAJOR_SECTION_SCROLL}>
      <Disclosure
        open={open}
        onOpenChange={setOpen}
        heading="h3"
        title={
          <span id={titleId} className={MAJOR_HEADING}>
            {REVIEW_TEXT.fix.groups[section]}
          </span>
        }
        aside={aside}
      >
        {children}
      </Disclosure>
    </section>
  );
}
