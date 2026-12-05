import { importProviders } from "@/lib/api/practice";
import type { Provider } from "@/lib/api/types";

export function importProviderRows(csv: string): Promise<number> {
  return importProviders(csv).then((result) => result.imported);
}

export function activeFirst(list: Provider[]): Provider[] {
  return [...list.filter((provider) => provider.active), ...list.filter((provider) => !provider.active)];
}
