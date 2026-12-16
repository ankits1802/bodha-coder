"use client";

import { AreaGuard } from "@/components/shared/AreaGuard";
import { RuleChecks } from "@/components/shared/project-rules/RuleChecks";
import { AddPracticeRules, RulesPanel } from "@/components/shared/project-rules/RulesEditor";
import { RULE_TEXT } from "@/components/shared/project-rules/strings";
import { useProjectRules } from "@/components/shared/project-rules/useProjectRules";
import { ButtonLink } from "@/components/ui/ButtonLink";
import { PageHeader } from "@/components/ui/PageHeader";
import { useRemote } from "@/hooks/useRemote";
import { getAuditProject } from "@/lib/api/audits";
import { auditPath } from "@/lib/paths";
import { canReach } from "@/lib/roles";
import { useSession } from "@/lib/session/useSession";

export function RulesScreen({ projectId }: { projectId: string }) {
  const { user } = useSession();
  const allowed = canReach(user, "audit");
  const project = useRemote(`audit:${projectId}`, () => getAuditProject(projectId));
  const rules = useProjectRules(allowed ? projectId : null);
  const loaded = project.state.status === "success" ? project.state.data : null;
  const name = loaded?.name;
  const checkable = allowed && loaded?.status === "open";
  const back = (
    <ButtonLink href={auditPath(projectId)} variant="plain" size="sm">
      {name ?? RULE_TEXT.back}
    </ButtonLink>
  );
  return (
    <>
      <PageHeader
        title={RULE_TEXT.title}
        subtitle={name}
        actions={
          <>
            {back}
            {checkable ? <RuleChecks projectId={projectId} onFinished={rules.rules.reload} /> : null}
          </>
        }
      />
      <AreaGuard area="audit">{allowed ? <RulesPanel state={rules} addLink={<AddPracticeRules />} /> : null}</AreaGuard>
    </>
  );
}
