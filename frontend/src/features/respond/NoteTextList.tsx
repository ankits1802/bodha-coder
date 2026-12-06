import { HighlightedText } from "@/components/shared/HighlightedText";
import type { Mark } from "@/lib/highlight";
import { DOCUMENT_SOURCE, type NoteRevision } from "./providerNote";
import { RESPOND_TEXT } from "./strings";

interface NoteTextListProps {
  texts: readonly NoteRevision[];
  marks: Mark[];
}

const SECTION_LABEL = "m-0 mb-1 font-sans text-caption font-semibold text-tertiary";

export function NoteTextList({ texts, marks }: NoteTextListProps) {
  return texts.map((text) =>
    text.source === DOCUMENT_SOURCE ? (
      <section key={text.revision} aria-label={RESPOND_TEXT.noteText}>
        <HighlightedText text={text.text} marks={marks} />
      </section>
    ) : (
      <section key={text.revision} className="rounded-field bg-chip px-4 py-3.5">
        <h3 className={SECTION_LABEL}>{RESPOND_TEXT.addendum}</h3>
        <p className="m-0 whitespace-pre-wrap">{text.text}</p>
      </section>
    ),
  );
}
