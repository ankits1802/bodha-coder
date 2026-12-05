import type { Metadata } from "next";
import { MyNotesScreen } from "@/features/my-notes/MyNotesScreen";
import { MY_NOTES_TEXT } from "@/features/my-notes/strings";

export const metadata: Metadata = { title: MY_NOTES_TEXT.title };

export default function MyNotesPage() {
  return <MyNotesScreen />;
}
