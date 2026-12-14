"use client";

import { useState } from "react";
import { ConfirmDialog } from "@/components/shared/ConfirmDialog";
import { SHARED_TEXT } from "@/components/shared/strings";
import { Button } from "@/components/ui/Button";
import { ButtonLink } from "@/components/ui/ButtonLink";
import { DownloadButton } from "@/components/ui/DownloadButton";
import { PageHeader } from "@/components/ui/PageHeader";
import { StatusDot } from "@/components/ui/StatusDot";
import { useAction } from "@/hooks/useAction";
import { closeAuditProject, downloadAuditReport } from "@/lib/api/audits";
import type { AuditProjectDetail, CoderImport as CoderImportResult } from "@/lib/api/types";
import { AUDIT_PATH, auditRulesPath, auditUploadPath } from "@/lib/paths";
import { projectCodes, projectDates } from "../auditFacts";
import { AUDIT_TEXT } from "../strings";
import { CoderImport } from "./CoderImport";

const words = AUDIT_TEXT.project;

interface ProjectHeaderProps {
  project: AuditProjectDetail;
  onChanged: () => void;
  onImported: (result: CoderImportResult) => void;
}

function CloseProject({ projectId, onClosed }: { projectId: string; onClosed: () => void }) {
  const [open, setOpen] = useState(false);
  const action = useAction(closeAuditProject);

  async function confirm(): Promise<void> {
    if ((await action.run(projectId)).ok) {
      setOpen(false);
      onClosed();
    }
  }

  return (
    <>
      <Button variant="plain" onClick={() => setOpen(true)}>
        {words.close}
      </Button>
      <ConfirmDialog
        open={open}
        title={words.closeTitle}
        confirmLabel={words.closeConfirm}
        cancelLabel={words.cancel}
        pending={action.pending}
        error={action.error}
        onConfirm={() => void confirm()}
        onClose={() => setOpen(false)}
      />
    </>
  );
}

export function ProjectHeader({ project, onChanged, onImported }: ProjectHeaderProps) {
  const open = project.status === "open";
  const actions = (
    <>
      <ButtonLink href={AUDIT_PATH} variant="plain" size="sm">
        {words.back}
      </ButtonLink>
      {open ? <CloseProject projectId={project.id} onClosed={onChanged} /> : null}
      {open ? <ButtonLink href={auditUploadPath(project.id)}>{words.uploadMore}</ButtonLink> : null}
      <ButtonLink href={auditRulesPath(project.id)}>{words.rules}</ButtonLink>
      <CoderImport projectId={project.id} onImported={onImported} />
      <DownloadButton variant="primary" label={words.download} fileName="bodha-audit.csv" download={() => downloadAuditReport(project.id)} />
    </>
  );
  return (
    <div className="flex flex-col gap-2">
      <PageHeader title={project.name} subtitle={words.facts(project.provider_name, projectDates(project), projectCodes(project))} actions={actions} />
      <StatusDot tone="neutral">{SHARED_TEXT.audit.notContacted}</StatusDot>
    </div>
  );
}
