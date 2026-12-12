import type { Metadata } from "next";
import { ProjectsScreen } from "@/features/audit/ProjectsScreen";
import { AUDIT_TEXT } from "@/features/audit/strings";

export const metadata: Metadata = { title: AUDIT_TEXT.title };

export default function AuditPage() {
  return <ProjectsScreen />;
}
