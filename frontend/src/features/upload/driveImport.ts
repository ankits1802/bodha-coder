import { isFolder } from "@/lib/googleDrive/driveItem";
import type { TokenSource } from "@/lib/googleDrive/driveTokens";
import { openPicker, type OpenPicker, type PickerPlace, type PickerSettings } from "@/lib/googleDrive/googlePicker";
import type { GoogleNamespace } from "@/lib/googleDrive/googleScripts";
import { downloadAll, type DriveFailure, type DriveProgress } from "./driveDownloads";
import { listFolders, type FolderListing, type FolderOutcome } from "./driveFolders";
import { reportDriveFailures } from "./driveReports";
import { safeName, sortPlaced, type DriveSkip } from "./driveSorting";
import { UPLOAD_TEXT } from "./strings";

export type { DriveFailure, FailReason } from "./driveDownloads";
export type { FolderOutcome } from "./driveFolders";
export type { DriveSkip, SkipReason } from "./driveSorting";

export interface DriveImport {
  files: File[];
  skipped: DriveSkip[];
  failed: DriveFailure[];
  folders: FolderOutcome[];
}

export interface DriveSteps {
  shown: (picker: OpenPicker) => void;
  listing: (found: number) => void;
  progress: DriveProgress;
}

export interface DriveSource {
  google: GoogleNamespace;
  settings: PickerSettings;
  tokens: TokenSource;
  signal?: AbortSignal;
}

const NOTHING_LISTED: FolderListing = { items: [], folders: [] };

export async function importFromDrive(source: DriveSource, maxFileMb: number, steps: DriveSteps, within: PickerPlace | null): Promise<DriveImport | null> {
  const picker = openPicker(source.google, source.settings, await source.tokens.token(), UPLOAD_TEXT.drive.picker, within);
  steps.shown(picker);
  const picked = await picker.picked;
  if (!picked || picked.length === 0) return null;
  const folders = picked.filter(isFolder);
  const listing = folders.length > 0 ? await listFolders(source.tokens, folders, steps.listing) : NOTHING_LISTED;
  const inside = within ? [safeName(within.name)] : [];
  const loose = picked.filter((item) => !isFolder(item)).map((item) => ({ item, folders: inside }));
  const sorted = sortPlaced([...loose, ...listing.items], maxFileMb);
  const { errors, ...downloaded } = await downloadAll(source.tokens, sorted.notes, steps.progress, source.signal);
  reportDriveFailures(errors);
  return { ...downloaded, skipped: sorted.skipped, folders: listing.folders };
}
