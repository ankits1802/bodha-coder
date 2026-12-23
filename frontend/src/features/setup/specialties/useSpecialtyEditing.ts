"use client";

import { useState } from "react";
import { mayLeave } from "@/components/shared/leave-guard/leaveGuard";
import { showToast } from "@/components/shared/toast/toastStore";
import { useAction } from "@/hooks/useAction";
import { ApiError } from "@/lib/api/errors";
import { restoreSpecialtyList, saveSpecialtyList } from "@/lib/api/specialtyLists";
import type { RuleParams, SpecialtyDraft, SpecialtyList } from "@/lib/api/types";
import {
  EMPTY_DRAFT,
  draftOf,
  savedList,
  withCodes,
  withDrafted,
  withoutCode,
  withoutRule,
  withParams,
  type ListDraft,
} from "./specialtyDraft";
import { SPECIALTY_TEXT } from "./strings";
import { useUnfinishedParts, type MarkUnfinished } from "./useUnfinished";

const CONFLICT = 409;

export interface SpecialtyEditing {
  draft: ListDraft | null;
  open: boolean;
  changed: boolean;
  unfinished: boolean;
  outdated: boolean;
  pending: boolean;
  error: string | null;
  markUnfinished: MarkUnfinished;
  reload: () => void;
  edit: () => void;
  startOver: () => void;
  cancel: () => void;
  addCodes: (typed: string) => void;
  removeCode: (code: string) => void;
  addRules: (drafted: SpecialtyDraft["rules"]) => void;
  changeRule: (key: string, params: RuleParams) => void;
  removeRule: (key: string) => void;
  save: () => Promise<void>;
  restore: () => Promise<boolean>;
}

interface ListHandlers {
  onChanged: (list: SpecialtyList) => void;
  onReload: () => void;
}

function differs(draft: ListDraft, list: SpecialtyList): boolean {
  return JSON.stringify(savedList(draft, list)) !== JSON.stringify(savedList(draftOf(list), list));
}

export function useSpecialtyEditing(list: SpecialtyList, { onChanged, onReload }: ListHandlers): SpecialtyEditing {
  const [draft, setDraft] = useState<ListDraft | null>(null);
  const [batch, setBatch] = useState(0);
  const [outdated, setOutdated] = useState(false);
  const unfinished = useUnfinishedParts();
  const saving = useAction(noticing(saveSpecialtyList));
  const restoring = useAction(noticing(restoreSpecialtyList));
  const pending = saving.pending || restoring.pending;
  const change = (next: (current: ListDraft) => ListDraft) => setDraft((current) => (current === null ? null : next(current)));

  function noticing<A extends unknown[], R>(call: (...args: A) => Promise<R>): (...args: A) => Promise<R> {
    return async (...args: A): Promise<R> => {
      try {
        return await call(...args);
      } catch (error) {
        setOutdated(error instanceof ApiError && error.status === CONFLICT);
        throw error;
      }
    };
  }

  function open(next: ListDraft | null): void {
    setOutdated(false);
    saving.clearError();
    restoring.clearError();
    setDraft(next);
  }

  async function save(): Promise<void> {
    if (draft === null) return;
    const outcome = await saving.run(list.key, savedList(draft, list));
    if (!outcome.ok) return;
    setDraft(null);
    showToast(SPECIALTY_TEXT.saved(list.name));
    onChanged(outcome.value);
  }

  function reload(): void {
    if (!mayLeave()) return;
    open(null);
    onReload();
  }

  async function restore(): Promise<boolean> {
    const outcome = await restoring.run(list.key, list.provider_id, list.revision);
    if (!outcome.ok) return false;
    showToast(SPECIALTY_TEXT.restored(list.name));
    onChanged(outcome.value);
    return true;
  }

  return {
    draft,
    open: draft !== null && !pending,
    changed: draft !== null && (unfinished.any || differs(draft, list)),
    unfinished: unfinished.any,
    outdated,
    pending,
    markUnfinished: unfinished.mark,
    reload,
    error: saving.error ?? restoring.error,
    edit: () => open(draftOf(list)),
    startOver: () => open(EMPTY_DRAFT),
    cancel: () => open(null),
    addCodes: (typed) => change((current) => withCodes(current, typed)),
    removeCode: (code) => change((current) => withoutCode(current, code)),
    addRules: (drafted) => {
      setBatch(batch + 1);
      change((current) => withDrafted(current, drafted, `new-${batch}`));
    },
    changeRule: (key, params) => change((current) => withParams(current, key, params)),
    removeRule: (key) => change((current) => withoutRule(current, key)),
    save,
    restore,
  };
}
