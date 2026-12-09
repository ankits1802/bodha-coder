"use client";

import { Disclosure } from "@/components/ui/Disclosure";
import { REVIEW_TEXT } from "../strings";
import { useComments } from "../useNoteComments";
import { CommentThread } from "./CommentThread";

const WORDS = REVIEW_TEXT.comments;

export function FindingThread({ findingKey, title }: { findingKey: string; title: string }) {
  const api = useComments();
  if (!api) return null;
  const count = api.comments.filter((comment) => comment.finding_key === findingKey && !comment.removed).length;
  return (
    <Disclosure title={WORDS.toggle(count)} heading="h5" size="sm">
      <CommentThread api={api} findingKey={findingKey} label={WORDS.on(title)} />
    </Disclosure>
  );
}
