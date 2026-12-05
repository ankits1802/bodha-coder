import type { Metadata } from "next";
import { AccountNoteScreen } from "@/features/respond/AccountNoteScreen";
import { RESPOND_TEXT } from "@/features/respond/strings";

export const metadata: Metadata = { title: RESPOND_TEXT.noteTitle };

export default async function MyNotePage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return <AccountNoteScreen noteId={id} />;
}
