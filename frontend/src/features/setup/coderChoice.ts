import type { CoderOption } from "@/lib/api/types";

export function isChosen(chosen: readonly string[], id: string): boolean {
  return chosen.length === 0 || chosen.includes(id);
}

export function isLastChosen(chosen: readonly string[], coders: readonly CoderOption[], id: string): boolean {
  const count = chosen.length === 0 ? coders.length : chosen.length;
  return count === 1 && isChosen(chosen, id);
}

export function chosenAfter(chosen: readonly string[], coders: readonly CoderOption[], id: string, on: boolean): string[] {
  const all = coders.map((coder) => coder.id);
  const current = new Set(chosen.length === 0 ? all : chosen);
  if (on) current.add(id);
  else current.delete(id);
  const next = all.filter((coder) => current.has(coder));
  return next.length === all.length ? [] : next;
}

export function activeChosen(chosen: readonly string[], coders: readonly CoderOption[]): string[] {
  const active = new Set(coders.map((coder) => coder.id));
  return chosen.filter((id) => active.has(id)).sort();
}
