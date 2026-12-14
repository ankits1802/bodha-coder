"use client";

import { useId } from "react";
import type { Finding } from "@/lib/api/types";
import { markTone } from "../findings";
import { evidenceRowKey, SECTIONS } from "../reviewTabs";
import { REVIEW_TEXT } from "../strings";
import { useComments } from "../useNoteComments";
import { visitLevel } from "../visitLevel";
import { CommentThread } from "./CommentThread";
import { DetailRow } from "./DetailRow";
import { QuoteList } from "./QuoteButton";
import { VisitLevelRows } from "./VisitLevelRows";

const WORDS = REVIEW_TEXT.overview;

export function EvidenceRow({ em, inChanges }: { em: Finding; inChanges: boolean }) {
  const level = visitLevel(em);
  if (em.evidence.length === 0 && !level) return null;
  return (
    <div data-finding-key={inChanges ? undefined : evidenceRowKey(em.key)} className="scroll-mt-16 scroll-mb-32">
      <DetailRow id={SECTIONS.evidence} title={REVIEW_TEXT.evidence} aside={WORDS.evidenceCount(em.evidence.length)}>
        <QuoteList quotes={em.evidence} tone={markTone(em)} variant="block" />
        {level ? <VisitLevelRows rows={level.rows} /> : null}
      </DetailRow>
    </div>
  );
}

export function NoteComment() {
  const headingId = useId();
  const api = useComments();
  if (!api) return null;
  return (
    <section aria-labelledby={headingId} className="flex flex-col gap-2">
      <h2 id={headingId} className="m-0 font-sans text-body-lg font-semibold text-label">
        {WORDS.comment}
      </h2>
      <CommentThread api={api} findingKey={null} label={REVIEW_TEXT.comments.note} />
    </section>
  );
}
