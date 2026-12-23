import { codeList } from "@/components/shared/project-rules/ruleWords";
import type { ListedCode, ListedRule, RuleParams, SpecialtyDraft, SpecialtyList, SpecialtyListInput, SpecialtySummary } from "@/lib/api/types";

export interface DraftRule extends Omit<ListedRule, "id"> {
  id: string | null;
  key: string;
}

export interface ListDraft {
  codes: ListedCode[];
  rules: DraftRule[];
}

export const EMPTY_DRAFT: ListDraft = { codes: [], rules: [] };

export function draftOf(list: SpecialtyList): ListDraft {
  return { codes: list.codes, rules: list.rules.map((rule) => ({ ...rule, key: rule.id })) };
}

export function withCodes(draft: ListDraft, typed: string): ListDraft {
  const listed = new Set(draft.codes.map((item) => item.code));
  const added = codeList(typed).filter((code) => !listed.has(code));
  return { ...draft, codes: [...draft.codes, ...added.map((code) => ({ code, label: null }))] };
}

export function withoutCode(draft: ListDraft, code: string): ListDraft {
  return { ...draft, codes: draft.codes.filter((item) => item.code !== code) };
}

export function withDrafted(draft: ListDraft, drafted: SpecialtyDraft["rules"], key: string): ListDraft {
  const added = drafted.map((rule, index) => ({ ...rule, id: null, key: `${key}-${index}`, needs: "", url: null }));
  return { ...draft, rules: [...draft.rules, ...added] };
}

export function withParams(draft: ListDraft, key: string, params: RuleParams): ListDraft {
  return { ...draft, rules: draft.rules.map((rule) => (rule.key === key ? { ...rule, params } : rule)) };
}

export function withoutRule(draft: ListDraft, key: string): ListDraft {
  return { ...draft, rules: draft.rules.filter((rule) => rule.key !== key) };
}

export function savedList(draft: ListDraft, list: SpecialtyList): SpecialtyListInput {
  return {
    provider_id: list.provider_id,
    revision: list.revision,
    codes: draft.codes.map((item) => item.code),
    rules: draft.rules.map(({ id, kind, params, source }) => ({ id, kind, params, source: id === null ? source : null })),
  };
}

export function matching(specialties: readonly SpecialtySummary[], typed: string): SpecialtySummary[] {
  const words = typed.trim().toLowerCase();
  const found = specialties.filter((item) => `${item.name} ${item.covers}`.toLowerCase().includes(words));
  return [...found.filter((item) => item.providers > 0), ...found.filter((item) => item.providers === 0)];
}

export function firstShown(specialties: readonly SpecialtySummary[], asked: string | null): string | null {
  const found = specialties.find((item) => item.key === asked) ?? specialties.find((item) => item.providers > 0) ?? specialties[0];
  return found?.key ?? null;
}
