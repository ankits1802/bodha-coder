"use client";

import { useRouter } from "next/navigation";
import { useRef, useState } from "react";
import { AreaGuard } from "@/components/shared/AreaGuard";
import { ButtonLink } from "@/components/ui/ButtonLink";
import { InlineAlert } from "@/components/ui/InlineAlert";
import { PageHeader } from "@/components/ui/PageHeader";
import { RemoteView } from "@/components/ui/RemoteView";
import { usePracticeToday } from "@/hooks/usePracticeToday";
import { useRemote } from "@/hooks/useRemote";
import { createAuditProject } from "@/lib/api/audits";
import { messageOf } from "@/lib/api/errors";
import { AUDIT_PATH, auditPath } from "@/lib/paths";
import { ProjectForm } from "./components/ProjectForm";
import { ProjectUploadWorkspace } from "./components/ProjectUploadWorkspace";
import { chosenCodes, draftProblems, emptyDraft, projectBody, type ProjectDraft } from "./projectDraft";
import { PROJECT_UPLOAD_TEXT } from "./projectStrings";
import { loadReferences, withOneProvider, type UploadReferences } from "./uploadReferences";
import { useNoProviders } from "./useNoProviders";

function NewProject({ references }: { references: UploadReferences }) {
  const router = useRouter();
  const today = usePracticeToday();
  const [draft, setDraft] = useState<ProjectDraft>(() => emptyDraft(references.providers[0]?.id ?? ""));
  const [tried, setTried] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const created = useRef<string | null>(null);

  async function prepare(): Promise<string | null> {
    if (created.current) return created.current;
    setTried(true);
    const body = projectBody(draft);
    if (!body) return null;
    try {
      created.current = (await createAuditProject(body)).id;
      return created.current;
    } catch (caught) {
      setError(messageOf(caught));
      return null;
    }
  }

  const form = (
    <>
      {error ? <InlineAlert tone="bad">{error}</InlineAlert> : null}
      <ProjectForm draft={draft} providers={references.providers} problems={tried ? draftProblems(draft) : []} today={today} onChange={setDraft} />
    </>
  );
  return (
    <ProjectUploadWorkspace
      key={draft.providerId}
      references={withOneProvider(references, draft.providerId)}
      maxFileMb={references.maxFileMb}
      scope={{ id: null, providerId: draft.providerId }}
      codes={chosenCodes(draft)}
      startLabel={PROJECT_UPLOAD_TEXT.start.create}
      prepare={prepare}
      onDone={(projectId) => router.push(auditPath(projectId))}
    >
      {form}
    </ProjectUploadWorkspace>
  );
}

export function NewProjectScreen() {
  const references = useRemote("upload:references", loadReferences);
  const noProviders = useNoProviders();
  const text = { loading: PROJECT_UPLOAD_TEXT.loading, empty: noProviders.empty, retry: PROJECT_UPLOAD_TEXT.retry };
  const back = (
    <ButtonLink href={AUDIT_PATH} variant="plain" size="sm">
      {PROJECT_UPLOAD_TEXT.back}
    </ButtonLink>
  );
  return (
    <>
      <PageHeader title={PROJECT_UPLOAD_TEXT.newTitle} actions={back} />
      <AreaGuard area="audit">
        <RemoteView
          panel
          state={references.state}
          text={text}
          isEmpty={(data) => data.providers.length === 0}
          emptyAction={noProviders.action}
          onRetry={references.reload}
        >
          {(data) => <NewProject references={data} />}
        </RemoteView>
      </AreaGuard>
    </>
  );
}
