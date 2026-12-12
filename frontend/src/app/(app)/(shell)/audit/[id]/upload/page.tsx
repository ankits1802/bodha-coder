import type { Metadata } from "next";
import { ProjectUploadScreen } from "@/features/upload/ProjectUploadScreen";
import { PROJECT_UPLOAD_TEXT } from "@/features/upload/projectStrings";

export const metadata: Metadata = { title: PROJECT_UPLOAD_TEXT.moreTitle };

export default async function AuditUploadPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return <ProjectUploadScreen projectId={id} />;
}
