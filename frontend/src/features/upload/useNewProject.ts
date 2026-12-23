"use client";

import { useRef, useState } from "react";
import { createAuditProject } from "@/lib/api/audits";
import { messageOf } from "@/lib/api/errors";
import type { NewAuditProject } from "@/lib/api/types";
import { auditUploadPath } from "@/lib/paths";
import { draftProblems, projectBody, type DraftProblem, type ProjectDraft } from "./projectDraft";

export interface NewProject {
  id: string | null;
  draft: ProjectDraft;
  problems: DraftProblem[];
  error: string | null;
  locked: boolean;
  edit: (draft: ProjectDraft) => void;
  prepare: () => Promise<string | null>;
}

export function useNewProject(initial: ProjectDraft): NewProject {
  const [created, setCreated] = useState<string | null>(null);
  const [draft, setDraft] = useState(initial);
  const [tried, setTried] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [locked, setLocked] = useState(false);
  const creating = useRef<Promise<string | null> | null>(null);

  async function create(body: NewAuditProject): Promise<string | null> {
    try {
      const { id } = await createAuditProject(body);
      window.history.replaceState(null, "", auditUploadPath(id));
      setCreated(id);
      return id;
    } catch (caught) {
      creating.current = null;
      setLocked(false);
      setError(messageOf(caught));
      return null;
    }
  }

  function prepare(): Promise<string | null> {
    if (creating.current) return creating.current;
    setTried(true);
    const body = projectBody(draft);
    if (!body) return Promise.resolve(null);
    setError(null);
    setLocked(true);
    creating.current = create(body);
    return creating.current;
  }

  return { id: created, draft, problems: tried ? draftProblems(draft) : [], error, locked, edit: setDraft, prepare };
}
