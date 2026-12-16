import { DriveRequestError, folderPlace, listPage, type DriveFolder, type DrivePage } from "@/lib/googleDrive/driveFiles";
import { isFolder, type DriveItem } from "@/lib/googleDrive/driveItem";
import type { TokenSource } from "@/lib/googleDrive/driveTokens";
import { DRIVE_RETRIES } from "./driveDownloads";
import { safeName, type PlacedItem } from "./driveSorting";
import { pause, withRetries } from "./uploadRetry";

export interface FolderOutcome {
  id: string;
  name: string;
  found: number;
  refused: boolean;
}

export interface FolderListing {
  items: PlacedItem[];
  folders: FolderOutcome[];
}

interface Waiting {
  folder: DriveItem;
  place: DriveFolder;
  path: string[];
  top: FolderOutcome;
}

async function refusedAsNull<T>(ask: () => Promise<T>): Promise<T | null> {
  try {
    return await ask();
  } catch (error) {
    if (error instanceof DriveRequestError) return null;
    throw error;
  }
}

async function childrenOf(tokens: TokenSource, place: DriveFolder, onPage: (listed: number) => void): Promise<DriveItem[] | null> {
  const children: DriveItem[] = [];
  let pageToken: string | null = null;
  do {
    const asked: string | null = pageToken;
    const page: DrivePage | null = await refusedAsNull(() => withRetries(() => listPage(tokens, place, asked), pause, DRIVE_RETRIES));
    if (page === null || page.incomplete) return null;
    children.push(...page.items);
    onPage(children.filter((child) => !isFolder(child)).length);
    pageToken = page.next;
  } while (pageToken);
  return children;
}

function refuse(listing: FolderListing, waiting: Waiting): void {
  if (waiting.top.id === waiting.folder.id) waiting.top.refused = true;
  else listing.folders.push({ id: waiting.folder.id, name: waiting.folder.name, found: 0, refused: true });
}

function place(listing: FolderListing, waiting: Waiting, children: DriveItem[], queue: Waiting[]): number {
  let found = 0;
  for (const child of children) {
    if (isFolder(child)) {
      const inside: DriveFolder = { id: child.id, sharedDrive: waiting.place.sharedDrive };
      queue.push({ folder: child, place: inside, path: [...waiting.path, safeName(child.name)], top: waiting.top });
    } else {
      listing.items.push({ item: child, folders: waiting.path });
      found += 1;
    }
  }
  waiting.top.found += found;
  return found;
}

async function topFolders(tokens: TokenSource, folders: DriveItem[], listing: FolderListing): Promise<Waiting[]> {
  const queue: Waiting[] = [];
  for (const folder of folders) {
    const top: FolderOutcome = { id: folder.id, name: folder.name, found: 0, refused: false };
    listing.folders.push(top);
    const where = await refusedAsNull(() => withRetries(() => folderPlace(tokens, folder.id), pause, DRIVE_RETRIES));
    if (where) queue.push({ folder, place: where, path: [safeName(folder.name)], top });
  }
  return queue;
}

export async function listFolders(tokens: TokenSource, folders: DriveItem[], onFound: (found: number) => void): Promise<FolderListing> {
  const listing: FolderListing = { items: [], folders: [] };
  let found = 0;
  onFound(found);
  const queue = await topFolders(tokens, folders, listing);
  const seen = new Set<string>();
  for (let waiting = queue.shift(); waiting; waiting = queue.shift()) {
    if (seen.has(waiting.folder.id)) continue;
    seen.add(waiting.folder.id);
    const before = found;
    const children = await childrenOf(tokens, waiting.place, (listed) => onFound(before + listed));
    if (children === null || children.length === 0) refuse(listing, waiting);
    else found += place(listing, waiting, children, queue);
  }
  for (const top of listing.folders) top.refused ||= top.found === 0;
  return listing;
}
