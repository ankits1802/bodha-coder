"use client";

import { AreaGuard } from "@/components/shared/AreaGuard";
import { RulesEditor } from "@/components/shared/project-rules/RulesEditor";
import { RULE_TEXT } from "@/components/shared/project-rules/strings";
import { ButtonLink } from "@/components/ui/ButtonLink";
import { PageHeader } from "@/components/ui/PageHeader";
import { useRemote } from "@/hooks/useRemote";
import { getAuditProject } from "@/lib/api/audits";
import { auditPath } from "@/lib/paths";
import { canReach } from "@/lib/roles";
import { useSession } from "@/lib/session/useSession";

export function RulesScreen({ projectId }: { projectId: string }) {
  const { user } = useSession();
  const project = useRemote(`audit:${projectId}`, () => getAuditProject(projectId));
  const name = project.state.status === "success" ? project.state.data.name : undefined;
  const back = (
    <ButtonLink href={auditPath(projectId)} variant="plain" size="sm">
      {name ?? RULE_TEXT.back}
    </ButtonLink>
  );
  return (
    <>
      <PageHeader title={RULE_TEXT.title} subtitle={name} actions={back} />
      <AreaGuard area="audit">{user && canReach(user, "audit") ? <RulesEditor projectId={projectId} /> : null}</AreaGuard>
    </>
  );
}
