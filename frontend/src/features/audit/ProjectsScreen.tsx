"use client";

import { AreaGuard } from "@/components/shared/AreaGuard";
import { ButtonLink } from "@/components/ui/ButtonLink";
import { PageHeader } from "@/components/ui/PageHeader";
import { RemoteView } from "@/components/ui/RemoteView";
import { useRemote } from "@/hooks/useRemote";
import { getAuditProjects } from "@/lib/api/audits";
import { NEW_AUDIT_PATH } from "@/lib/paths";
import { canReach } from "@/lib/roles";
import { useSession } from "@/lib/session/useSession";
import { ProjectTotals, ProjectsTable } from "./components/ProjectsTable";
import { AUDIT_TEXT } from "./strings";

const REMOTE_TEXT = { loading: AUDIT_TEXT.loading, empty: AUDIT_TEXT.empty, retry: AUDIT_TEXT.retry };

function NewProjectLink() {
  return (
    <ButtonLink href={NEW_AUDIT_PATH} variant="primary">
      {AUDIT_TEXT.newProject}
    </ButtonLink>
  );
}

function Projects() {
  const projects = useRemote("audit:projects", getAuditProjects);
  return (
    <RemoteView panel state={projects.state} text={REMOTE_TEXT} isEmpty={(data) => data.projects.length === 0} onRetry={projects.reload}>
      {(data) => (
        <>
          <ProjectTotals totals={data.totals} />
          <ProjectsTable projects={data.projects} />
        </>
      )}
    </RemoteView>
  );
}

export function ProjectsScreen() {
  const { user } = useSession();
  const allowed = canReach(user, "auditReview");
  const manages = canReach(user, "audit");
  return (
    <>
      <PageHeader title={AUDIT_TEXT.title} actions={manages ? <NewProjectLink /> : null} />
      <AreaGuard area="auditReview">{allowed ? <Projects /> : null}</AreaGuard>
    </>
  );
}
