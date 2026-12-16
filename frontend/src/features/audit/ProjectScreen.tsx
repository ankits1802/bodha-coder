"use client";

import { useState } from "react";
import { AreaGuard } from "@/components/shared/AreaGuard";
import { RULE_TEXT } from "@/components/shared/project-rules/strings";
import { Button } from "@/components/ui/Button";
import { ButtonLink } from "@/components/ui/ButtonLink";
import { InlineAlert } from "@/components/ui/InlineAlert";
import { PageHeader } from "@/components/ui/PageHeader";
import { RemoteView } from "@/components/ui/RemoteView";
import { StatusDot } from "@/components/ui/StatusDot";
import { useRemote } from "@/hooks/useRemote";
import { getAuditProject, getAuditProjectReview, getProjectRules } from "@/lib/api/audits";
import type { AuditProjectDetail, CoderImport } from "@/lib/api/types";
import { AUDIT_PATH } from "@/lib/paths";
import { canReach } from "@/lib/roles";
import { useSession } from "@/lib/session/useSession";
import { projectCodes, projectDates } from "./auditFacts";
import { ProjectFigures, ProjectProgress } from "./components/ProjectFigures";
import { ProjectFlags } from "./components/ProjectFlags";
import { ProjectHeader } from "./components/ProjectHeader";
import { ProjectNotes } from "./components/ProjectNotes";
import { ProjectReview } from "./components/ProjectReview";
import { AUDIT_TEXT } from "./strings";
import { useReloadOnChange } from "@/hooks/useReloadOnChange";
import { useWhileReading } from "@/hooks/useWhileReading";

const REMOTE_TEXT = { loading: AUDIT_TEXT.project.loading, empty: AUDIT_TEXT.empty, retry: AUDIT_TEXT.retry };
const REVIEW_TEXT = { loading: AUDIT_TEXT.review.loading, empty: AUDIT_TEXT.empty, retry: AUDIT_TEXT.retry };

function ImportOutcome({ result }: { result: CoderImport | null }) {
  if (!result) return null;
  return <InlineAlert tone={result.matched > 0 ? "ok" : "warn"}>{AUDIT_TEXT.coder.imported(result.matched, result.rows, result.invalid)}</InlineAlert>;
}

function RulesFailed({ onRetry }: { onRetry: () => void }) {
  const retry = (
    <Button size="sm" onClick={onRetry}>
      {RULE_TEXT.retry}
    </Button>
  );
  return (
    <InlineAlert tone="bad" action={retry}>
      {RULE_TEXT.rulesFailed}
    </InlineAlert>
  );
}

function Review({ projectId, version }: { projectId: string; version: number }) {
  const review = useRemote(`audit-review:${projectId}`, () => getAuditProjectReview(projectId));
  useReloadOnChange(version, review.reload);
  return <RemoteView state={review.state} text={REVIEW_TEXT} onRetry={review.reload}>{(data) => <ProjectReview review={data} />}</RemoteView>;
}

function ProjectBody({ project, version, onChanged }: { project: AuditProjectDetail; version: number; onChanged: () => void }) {
  const [imported, setImported] = useState<CoderImport | null>(null);
  const loaded = useRemote(`project-page-rules:${project.id}`, () => getProjectRules(project.id));
  useReloadOnChange(version, loaded.reload);
  const rules = loaded.state.status === "success" ? loaded.state.data.rules : [];
  const updating = loaded.state.status === "success" && loaded.state.data.pending;
  useWhileReading(updating, loaded.reload);
  return (
    <>
      <ProjectHeader
        project={project}
        onChanged={onChanged}
        onImported={(result) => {
          setImported(result);
          onChanged();
        }}
      />
      <ImportOutcome result={imported} />
      {loaded.state.status === "error" ? <RulesFailed onRetry={loaded.reload} /> : null}
      <ProjectProgress project={project} />
      <Review projectId={project.id} version={version} />
      <ProjectFigures project={project} />
      {updating ? (
        <p role="status" className="m-0">
          <StatusDot tone="neutral">{RULE_TEXT.practice.updating}</StatusDot>
        </p>
      ) : null}
      <ProjectFlags flags={project.flags} rules={rules} />
      <ProjectNotes projectId={project.id} codes={project.codes} version={version} rules={rules} />
    </>
  );
}

function Project({ projectId }: { projectId: string }) {
  const project = useRemote(`audit:${projectId}`, () => getAuditProject(projectId));
  const [version, setVersion] = useState(0);
  const refresh = () => {
    setVersion((current) => current + 1);
    project.reload();
  };
  useWhileReading(project.state.status === "success" && project.state.data.state === "reading", refresh);
  return (
    <RemoteView state={project.state} text={REMOTE_TEXT} onRetry={project.reload}>
      {(data) => <ProjectBody project={data} version={version} onChanged={refresh} />}
    </RemoteView>
  );
}

function ReviewOnly({ projectId }: { projectId: string }) {
  const review = useRemote(`audit-review:${projectId}`, () => getAuditProjectReview(projectId));
  const data = review.state.status === "success" ? review.state.data : null;
  const back = (
    <ButtonLink href={AUDIT_PATH} variant="plain" size="sm">
      {AUDIT_TEXT.project.back}
    </ButtonLink>
  );
  return (
    <>
      <PageHeader title={data?.name ?? AUDIT_TEXT.title} subtitle={data ? AUDIT_TEXT.project.facts(data.provider_name, projectDates(data), projectCodes(data)) : undefined} actions={back} />
      <RemoteView state={review.state} text={REVIEW_TEXT} onRetry={review.reload}>
        {(found) => <ProjectReview review={found} />}
      </RemoteView>
    </>
  );
}

export function ProjectScreen({ projectId }: { projectId: string }) {
  const { user } = useSession();
  if (canReach(user, "audit")) return <Project projectId={projectId} />;
  if (canReach(user, "auditReview")) return <ReviewOnly projectId={projectId} />;
  return (
    <>
      <PageHeader title={AUDIT_TEXT.title} />
      <AreaGuard area="auditReview">{null}</AreaGuard>
    </>
  );
}
