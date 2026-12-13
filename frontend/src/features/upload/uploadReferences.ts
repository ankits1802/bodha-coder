import { getPayers } from "@/lib/api/notes";
import { getPlaces, getProviders, getUploadLimits } from "@/lib/api/uploads";
import type { References } from "./uploadEntries";

export interface UploadReferences extends References {
  maxFileMb: number;
}

export async function loadReferences(): Promise<UploadReferences> {
  const [providers, places, payers, limits] = await Promise.all([getProviders(), getPlaces(), getPayers(), getUploadLimits()]);
  const codeSets = { from: limits.code_sets_from, through: limits.code_sets_through, visitRulesFrom: limits.visit_rules_from };
  return { providers: providers.filter((provider) => provider.active), places, payers, codeSets, maxFileMb: limits.max_file_mb };
}

export function withOneProvider<T extends References>(references: T, providerId: string): T {
  return { ...references, providers: references.providers.filter((provider) => provider.id === providerId) };
}
