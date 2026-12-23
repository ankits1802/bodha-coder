"use client";

import { useState } from "react";
import { showToast } from "@/components/shared/toast/toastStore";
import { useAction } from "@/hooks/useAction";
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

export interface SpecialtyEditing {
  draft: ListDraft | null;
  pending: boolean;
  error: string | null;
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

export function useSpecialtyEditing(list: SpecialtyList, onChanged: (list: SpecialtyList) => void): SpecialtyEditing {
  const [draft, setDraft] = useState<ListDraft | null>(null);
  const [batch, setBatch] = useState(0);
  const saving = useAction(saveSpecialtyList);
  const restoring = useAction(restoreSpecialtyList);
  const change = (next: (current: ListDraft) => ListDraft) => setDraft((current) => (current === null ? null : next(current)));

  function open(next: ListDraft | null): void {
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

  async function restore(): Promise<boolean> {
    const outcome = await restoring.run(list.key, list.provider_id, list.revision);
    if (!outcome.ok) return false;
    showToast(SPECIALTY_TEXT.restored(list.name));
    onChanged(outcome.value);
    return true;
  }

  return {
    draft,
    pending: saving.pending || restoring.pending,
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
