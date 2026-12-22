"use client";

import { Disclosure } from "@/components/ui/Disclosure";
import type { ProviderNotes } from "../fixSections";
import { FIX_SECTIONS } from "../fixSections";
import { useSection } from "../openSections";
import { REVIEW_TEXT } from "../strings";
import { MAJOR_HEADING } from "./MajorHeading";
import { ProviderNotesList } from "./ProviderNotesList";

export function FixNotes({ notes }: { notes: ProviderNotes }) {
  const [open, setOpen] = useSection(FIX_SECTIONS.notes, false);
  return (
    <Disclosure open={open} onOpenChange={setOpen} heading="h2" title={<span className={MAJOR_HEADING}>{REVIEW_TEXT.fix.notes}</span>}>
      <ProviderNotesList notes={notes} />
    </Disclosure>
  );
}
