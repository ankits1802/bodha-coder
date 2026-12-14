"use client";

import { useRouter } from "next/navigation";
import { AreaGuard } from "@/components/shared/AreaGuard";
import { ButtonLink } from "@/components/ui/ButtonLink";
import { EmptyState } from "@/components/ui/EmptyState";
import { PageHeader } from "@/components/ui/PageHeader";
import { RemoteView } from "@/components/ui/RemoteView";
import { useRemote } from "@/hooks/useRemote";
import { getAuditProject } from "@/lib/api/audits";
import type { AuditProjectDetail } from "@/lib/api/types";
import { auditPath } from "@/lib/paths";
import { ProjectUploadWorkspace } from "./components/ProjectUploadWorkspace";
import { PROJECT_UPLOAD_TEXT } from "./projectStrings";
import { loadReferences, withOneProvider, type UploadReferences } from "./uploadReferences";
import { useNoProviders } from "./useNoProviders";

interface ProjectUploadData {
  project: AuditProjectDetail;
  references: UploadReferences;
}


async function loadProject(projectId: string): Promise<ProjectUploadData> {
  const [project, references] = await Promise.all([getAuditProject(projectId), loadReferences()]);
  return { project, references: withOneProvider(references, project.provider_id) };
}

function ProjectUpload({ data }: { data: ProjectUploadData }) {
  const router = useRouter();
  const { project, references } = data;
  if (project.status === "closed") return <EmptyState title={PROJECT_UPLOAD_TEXT.closed} />;
  return (
    <ProjectUploadWorkspace
      references={references}
      maxFileMb={references.maxFileMb}
      picker={references.picker}
      scope={{ id: project.id, providerId: project.provider_id }}
      codes={project.billed_codes ?? null}
      startLabel={PROJECT_UPLOAD_TEXT.start.read}
      onDone={(projectId) => router.push(auditPath(projectId))}
    />
  );
}

export function ProjectUploadScreen({ projectId }: { projectId: string }) {
  const loaded = useRemote(`audit-upload:${projectId}`, () => loadProject(projectId));
  const name = loaded.state.status === "success" ? loaded.state.data.project.name : undefined;
  const noProviders = useNoProviders();
  const text = { loading: PROJECT_UPLOAD_TEXT.loadingProject, empty: noProviders.empty, retry: PROJECT_UPLOAD_TEXT.retry };
  const back = (
    <ButtonLink href={auditPath(projectId)} variant="plain" size="sm">
      {name ?? PROJECT_UPLOAD_TEXT.back}
    </ButtonLink>
  );
  return (
    <>
      <PageHeader title={PROJECT_UPLOAD_TEXT.moreTitle} subtitle={name} actions={back} />
      <AreaGuard area="audit">
        <RemoteView
          panel
          state={loaded.state}
          text={text}
          isEmpty={(data) => data.references.providers.length === 0}
          emptyAction={noProviders.action}
          onRetry={loaded.reload}
        >
          {(data) => <ProjectUpload data={data} />}
        </RemoteView>
      </AreaGuard>
    </>
  );
}
