import type { Metadata } from "next";
import { Suspense } from "react";
import { ProjectScreen } from "@/features/audit/ProjectScreen";
import { AUDIT_TEXT } from "@/features/audit/strings";

export const metadata: Metadata = { title: AUDIT_TEXT.title };

export default async function AuditProjectPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return (
    <Suspense>
      <ProjectScreen projectId={id} />
    </Suspense>
  );
}
