"use client";

import { useState } from "react";
import { AreaGuard } from "@/components/shared/AreaGuard";
import { InlineAlert } from "@/components/ui/InlineAlert";
import { PageHeader } from "@/components/ui/PageHeader";
import { RemoteView } from "@/components/ui/RemoteView";
import { useRemote } from "@/hooks/useRemote";
import { getAuditProject } from "@/lib/api/audits";
import type { AuditProjectDetail, CoderImport } from "@/lib/api/types";
import { canReach } from "@/lib/roles";
import { useSession } from "@/lib/session/useSession";
import { ProjectFigures, ProjectProgress } from "./components/ProjectFigures";
import { ProjectFlags } from "./components/ProjectFlags";
import { ProjectHeader } from "./components/ProjectHeader";
import { ProjectNotes } from "./components/ProjectNotes";
import { AUDIT_TEXT } from "./strings";

const REMOTE_TEXT = { loading: AUDIT_TEXT.project.loading, empty: AUDIT_TEXT.empty, retry: AUDIT_TEXT.retry };

function ImportOutcome({ result }: { result: CoderImport | null }) {
  if (!result) return null;
  return <InlineAlert tone={result.matched > 0 ? "ok" : "warn"}>{AUDIT_TEXT.coder.imported(result.matched, result.rows, result.invalid)}</InlineAlert>;
}

function ProjectBody({ project, onChanged }: { project: AuditProjectDetail; onChanged: () => void }) {
  const [imported, setImported] = useState<CoderImport | null>(null);
  const [version, setVersion] = useState(0);
  return (
    <>
      <ProjectHeader
        project={project}
        onChanged={onChanged}
        onImported={(result) => {
          setImported(result);
          setVersion((current) => current + 1);
          onChanged();
        }}
      />
      <ImportOutcome result={imported} />
      <ProjectProgress project={project} />
      <ProjectFigures project={project} />
      <ProjectFlags flags={project.flags} />
      <ProjectNotes projectId={project.id} codes={project.codes} version={version} />
    </>
  );
}

function Project({ projectId }: { projectId: string }) {
  const project = useRemote(`audit:${projectId}`, () => getAuditProject(projectId));
  return (
    <RemoteView state={project.state} text={REMOTE_TEXT} onRetry={project.reload}>
      {(data) => <ProjectBody project={data} onChanged={project.reload} />}
    </RemoteView>
  );
}

export function ProjectScreen({ projectId }: { projectId: string }) {
  const { user } = useSession();
  if (canReach(user, "audit")) return <Project projectId={projectId} />;
  return (
    <>
      <PageHeader title={AUDIT_TEXT.title} />
      <AreaGuard area="audit">{null}</AreaGuard>
    </>
  );
}
