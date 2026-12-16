"use client";

import { useState } from "react";
import { folderKindFrom, folderKindParam, openFolder } from "@/components/shared/visit-folders/visitFolders";
import { offsetFrom } from "@/components/ui/Pager";
import { useQueryParams, type QueryParams } from "@/hooks/useQueryParams";
import { useReloadOnChange } from "@/hooks/useReloadOnChange";
import { useRemote, type Remote } from "@/hooks/useRemote";
import { getAuditNoteFolders, getAuditNotes, type AuditNoteQuery, type AuditOutcome } from "@/lib/api/audits";
import type { AuditNotePage, FolderKind, ProjectFolders } from "@/lib/api/types";
import { FOLDER_PARAM, FOLDERS_PARAM } from "@/lib/paths";

export const OUTCOMES: readonly AuditOutcome[] = ["billed_higher", "billed_lower", "level_correct", "all"];
export const DEFAULT_OUTCOME: AuditOutcome = "billed_higher";
const OUTCOME_PARAM = "outcome";
const CODE_PARAM = "code";
const OFFSET_PARAM = "offset";
const RULE_PARAM = "rule";

export function outcomeFrom(value: string | null): AuditOutcome {
  return OUTCOMES.find((outcome) => outcome === value) ?? DEFAULT_OUTCOME;
}

export interface AuditNotes {
  query: AuditNoteQuery;
  kind: FolderKind;
  folders: Remote<ProjectFolders>;
  openId: string | null;
  folded: boolean;
  notes: Remote<AuditNotePage>;
  choose: (change: Partial<AuditNoteQuery>) => void;
  groupBy: (kind: FolderKind) => void;
  toggle: (folderId: string) => void;
}

function queryFrom(params: QueryParams): AuditNoteQuery {
  return {
    outcome: outcomeFrom(params.get(OUTCOME_PARAM)),
    code: params.get(CODE_PARAM),
    offset: offsetFrom(params.get(OFFSET_PARAM)),
    rule: params.get(RULE_PARAM),
    folder: params.get(FOLDER_PARAM),
  };
}

export function useAuditNotes(projectId: string, version: number): AuditNotes {
  const params = useQueryParams();
  const query = queryFrom(params);
  const kind = folderKindFrom(params.get(FOLDERS_PARAM));
  const filtered = `${projectId}:${query.outcome}:${query.code ?? ""}:${query.rule ?? ""}`;
  const folders = useRemote(`audit-folders:${filtered}:${kind}`, () => getAuditNoteFolders(projectId, query, kind));
  const [foldedId, setFoldedId] = useState<string | null>(null);
  const openId = folders.state.status === "success" ? openFolder(query.folder ?? "", folders.state.data.folders) : null;
  const asked: AuditNoteQuery = { ...query, folder: openId };
  const notes = useRemote(openId ? `audit-notes:${filtered}:${openId}:${query.offset}` : null, () => getAuditNotes(projectId, asked));
  useReloadOnChange(version, folders.reload);
  useReloadOnChange(version, notes.reload);

  function choose(change: Partial<AuditNoteQuery>): void {
    const next = { ...query, offset: 0, ...change };
    params.update({
      [OUTCOME_PARAM]: next.outcome === DEFAULT_OUTCOME ? null : next.outcome,
      [CODE_PARAM]: next.code,
      [OFFSET_PARAM]: next.offset > 0 ? String(next.offset) : null,
      [RULE_PARAM]: next.rule,
      [FOLDER_PARAM]: next.folder,
    });
  }

  function toggle(folderId: string): void {
    if (folderId === openId) {
      setFoldedId(foldedId === folderId ? null : folderId);
      return;
    }
    setFoldedId(null);
    choose({ folder: folderId });
  }

  const groupBy = (chosen: FolderKind) => params.update({ [FOLDERS_PARAM]: folderKindParam(chosen), [FOLDER_PARAM]: null, [OFFSET_PARAM]: null });
  return { query, kind, folders, openId, folded: openId !== null && foldedId === openId, notes, choose, groupBy, toggle };
}
