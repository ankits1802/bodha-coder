import { DriveRequestError, listPage, type DrivePage } from "@/lib/googleDrive/driveFiles";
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
  path: string[];
  top: FolderOutcome;
}

async function childrenOf(tokens: TokenSource, folderId: string, onPage: (listed: number) => void): Promise<DriveItem[] | null> {
  const children: DriveItem[] = [];
  let pageToken: string | null = null;
  try {
    do {
      const asked: string | null = pageToken;
      const page: DrivePage = await withRetries(() => listPage(tokens, folderId, asked), pause, DRIVE_RETRIES);
      children.push(...page.items);
      onPage(children.filter((child) => !isFolder(child)).length);
      pageToken = page.next;
    } while (pageToken);
  } catch (error) {
    if (error instanceof DriveRequestError) return null;
    throw error;
  }
  return children;
}

function refuse(listing: FolderListing, waiting: Waiting): void {
  if (waiting.top.id === waiting.folder.id) waiting.top.refused = true;
  else listing.folders.push({ id: waiting.folder.id, name: waiting.folder.name, found: 0, refused: true });
}

function place(listing: FolderListing, waiting: Waiting, children: DriveItem[], queue: Waiting[]): number {
  let found = 0;
  for (const child of children) {
    if (isFolder(child)) queue.push({ folder: child, path: [...waiting.path, safeName(child.name)], top: waiting.top });
    else {
      listing.items.push({ item: child, folders: waiting.path });
      found += 1;
    }
  }
  waiting.top.found += found;
  return found;
}

export async function listFolders(tokens: TokenSource, folders: DriveItem[], onFound: (found: number) => void): Promise<FolderListing> {
  const listing: FolderListing = { items: [], folders: [] };
  const queue: Waiting[] = folders.map((folder) => {
    const top: FolderOutcome = { id: folder.id, name: folder.name, found: 0, refused: false };
    listing.folders.push(top);
    return { folder, path: [safeName(folder.name)], top };
  });
  const seen = new Set<string>();
  let found = 0;
  onFound(found);
  for (let waiting = queue.shift(); waiting; waiting = queue.shift()) {
    if (seen.has(waiting.folder.id)) continue;
    seen.add(waiting.folder.id);
    const before = found;
    const children = await childrenOf(tokens, waiting.folder.id, (listed) => onFound(before + listed));
    if (children === null || children.length === 0) refuse(listing, waiting);
    else found += place(listing, waiting, children, queue);
  }
  for (const top of listing.folders) top.refused ||= top.found === 0;
  return listing;
}
