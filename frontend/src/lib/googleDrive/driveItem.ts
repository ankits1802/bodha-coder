export const GOOGLE_DOC_TYPE = "application/vnd.google-apps.document";
export const FOLDER_TYPE = "application/vnd.google-apps.folder";
const DIGITS: ReadonlySet<string> = new Set("0123456789");
const ID_CHARACTERS: ReadonlySet<string> = new Set("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_-");

export interface DriveItem {
  id: string;
  name: string;
  mimeType: string;
  sizeBytes: number | null;
}

export function textOf(value: unknown): string | null {
  return typeof value === "string" && value.length > 0 ? value : null;
}

export function sizeOf(value: unknown): number | null {
  if (typeof value === "number") return Number.isSafeInteger(value) && value >= 0 ? value : null;
  if (typeof value !== "string" || value.length === 0) return null;
  if (![...value].every((character) => DIGITS.has(character))) return null;
  const size = Number(value);
  return Number.isSafeInteger(size) ? size : null;
}

export function isDriveId(id: string): boolean {
  return id.length > 0 && [...id].every((character) => ID_CHARACTERS.has(character));
}

export function isFolder(item: DriveItem): boolean {
  return item.mimeType === FOLDER_TYPE;
}
