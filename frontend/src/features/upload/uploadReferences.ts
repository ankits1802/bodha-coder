import { getPayers } from "@/lib/api/notes";
import { getPlaces, getProviders } from "@/lib/api/uploads";
import type { References } from "./uploadEntries";

export async function loadReferences(): Promise<References> {
  const [providers, places, payers] = await Promise.all([getProviders(), getPlaces(), getPayers()]);
  return { providers: providers.filter((provider) => provider.active), places, payers };
}

export function withOneProvider(references: References, providerId: string): References {
  return { ...references, providers: references.providers.filter((provider) => provider.id === providerId) };
}
