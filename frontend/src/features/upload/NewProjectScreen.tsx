"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { AreaGuard } from "@/components/shared/AreaGuard";
import { RulesPanel } from "@/components/shared/project-rules/RulesEditor";
import { RulesRow } from "@/components/shared/project-rules/RulesRow";
import { RULE_TEXT } from "@/components/shared/project-rules/strings";
import { approvedCount, useProjectRules } from "@/components/shared/project-rules/useProjectRules";
import { ButtonLink } from "@/components/ui/ButtonLink";
import { Drawer } from "@/components/ui/Drawer";
import { InlineAlert } from "@/components/ui/InlineAlert";
import { PageHeader } from "@/components/ui/PageHeader";
import { RemoteView } from "@/components/ui/RemoteView";
import { usePracticeToday } from "@/hooks/usePracticeToday";
import { useRemote } from "@/hooks/useRemote";
import { AUDIT_PATH, auditPath } from "@/lib/paths";
import { ProjectForm } from "./components/ProjectForm";
import { ProjectUploadWorkspace } from "./components/ProjectUploadWorkspace";
import { chosenCodes, emptyDraft } from "./projectDraft";
import { PROJECT_UPLOAD_TEXT } from "./projectStrings";
import { loadReferences, withOneProvider, type UploadReferences } from "./uploadReferences";
import { useNewProject } from "./useNewProject";
import { useNoProviders } from "./useNoProviders";

function useRulesDrawer(prepare: () => Promise<string | null>) {
  const [projectId, setProjectId] = useState<string | null>(null);
  const [open, setOpen] = useState(false);
  const [needsProject, setNeedsProject] = useState(false);
  const rules = useProjectRules(projectId);

  async function show(): Promise<void> {
    const id = projectId ?? (await prepare());
    setNeedsProject(!id);
    if (!id) return;
    setProjectId(id);
    setOpen(true);
  }

  const row = <RulesRow approved={approvedCount(rules)} needsProject={needsProject} onOpen={() => void show()} />;
  const drawer = (
    <Drawer open={open} onClose={() => setOpen(false)} title={RULE_TEXT.title} closeLabel={RULE_TEXT.close}>
      {projectId ? (
        <div className="flex flex-col gap-4 p-5">
          <RulesPanel state={rules} />
        </div>
      ) : null}
    </Drawer>
  );
  return { row, drawer };
}

function NewProject({ references }: { references: UploadReferences }) {
  const router = useRouter();
  const today = usePracticeToday();
  const project = useNewProject(emptyDraft(references.providers[0]?.id ?? ""));
  const rules = useRulesDrawer(project.prepare);
  const { draft, error } = project;
  const form = (
    <>
      {error ? <InlineAlert tone="bad">{error}</InlineAlert> : null}
      <ProjectForm
        draft={draft}
        providers={references.providers}
        problems={project.problems}
        today={today}
        locked={project.locked}
        onChange={project.edit}
        rules={rules.row}
      />
      {rules.drawer}
    </>
  );
  return (
    <ProjectUploadWorkspace
      references={withOneProvider(references, draft.providerId)}
      maxFileMb={references.maxFileMb}
      picker={references.picker}
      scope={{ id: null, providerId: draft.providerId }}
      codes={chosenCodes(draft)}
      startLabel={PROJECT_UPLOAD_TEXT.start.create}
      prepare={project.prepare}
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
