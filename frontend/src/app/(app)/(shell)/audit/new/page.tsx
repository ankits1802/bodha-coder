import type { Metadata } from "next";
import { NewProjectScreen } from "@/features/upload/NewProjectScreen";
import { PROJECT_UPLOAD_TEXT } from "@/features/upload/projectStrings";

export const metadata: Metadata = { title: PROJECT_UPLOAD_TEXT.newTitle };

export default function NewAuditPage() {
  return <NewProjectScreen />;
}
