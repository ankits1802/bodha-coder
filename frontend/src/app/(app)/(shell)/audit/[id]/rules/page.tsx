import type { Metadata } from "next";
import { RULE_TEXT } from "@/components/shared/project-rules/strings";
import { RulesScreen } from "@/features/audit/RulesScreen";

export const metadata: Metadata = { title: RULE_TEXT.title };

export default async function AuditRulesPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return <RulesScreen projectId={id} />;
}
