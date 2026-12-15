import { getPayers } from "@/lib/api/notes";
import type { PickerConfig } from "@/lib/api/types";
import { getPickerConfig, getPlaces, getProviders, getUploadLimits } from "@/lib/api/uploads";
import { reportDriveFailures } from "./driveReports";
import type { References } from "./uploadEntries";

export interface UploadReferences extends References {
  maxFileMb: number;
  picker: PickerConfig | null;
}

async function pickerOrNone(): Promise<PickerConfig | null> {
  try {
    return await getPickerConfig();
  } catch (error) {
    reportDriveFailures([error]);
    return null;
  }
}

export async function loadReferences(): Promise<UploadReferences> {
  const [providers, places, payers, limits, picker] = await Promise.all([getProviders(), getPlaces(), getPayers(), getUploadLimits(), pickerOrNone()]);
  const codeSets = { from: limits.code_sets_from, through: limits.code_sets_through, visitRulesFrom: limits.visit_rules_from };
  return { providers: providers.filter((provider) => provider.active), places, payers, codeSets, maxFileMb: limits.max_file_mb, picker };
}

export function withOneProvider<T extends References>(references: T, providerId: string): T {
  return { ...references, providers: references.providers.filter((provider) => provider.id === providerId) };
}
