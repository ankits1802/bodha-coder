import type { DriveItem } from "./googlePicker";

export const DRIVE_FILES_URL = "https://www.googleapis.com/drive/v3/files";
const DRIVE_ID = /^[A-Za-z0-9_-]+$/;
const PAGE_SIZE = "1000";
const LISTED_FIELDS = "nextPageToken,files(id,name,mimeType)";

export class DriveRequestError extends Error {
  constructor(readonly status: number) {
    super(`Google Drive answered ${status}`);
  }
}

function driveId(id: string): string {
  if (!DRIVE_ID.test(id)) throw new Error(`"${id}" is not a Google Drive id`);
  return id;
}

async function driveGet(url: URL, token: string): Promise<Response> {
  const response = await fetch(url, {
    headers: { Authorization: `Bearer ${token}` },
    cache: "no-store",
    credentials: "omit",
    referrerPolicy: "no-referrer",
  });
  if (!response.ok) throw new DriveRequestError(response.status);
  return response;
}

function folderPage(folderId: string, pageToken: string | null): URL {
  const url = new URL(DRIVE_FILES_URL);
  const query = new URLSearchParams({
    q: `'${driveId(folderId)}' in parents and trashed = false`,
    fields: LISTED_FIELDS,
    pageSize: PAGE_SIZE,
    supportsAllDrives: "true",
    includeItemsFromAllDrives: "true",
  });
  if (pageToken) query.set("pageToken", pageToken);
  url.search = query.toString();
  return url;
}

function listedItems(body: unknown): { items: DriveItem[]; next: string | null } {
  const { files, nextPageToken } = (body ?? {}) as { files?: unknown; nextPageToken?: unknown };
  const items = (Array.isArray(files) ? files : []).filter(
    (file): file is DriveItem => typeof file?.id === "string" && typeof file?.name === "string" && typeof file?.mimeType === "string",
  );
  return { items, next: typeof nextPageToken === "string" && nextPageToken ? nextPageToken : null };
}

export async function listFolder(token: string, folderId: string): Promise<DriveItem[]> {
  const found: DriveItem[] = [];
  let pageToken: string | null = null;
  do {
    const page = listedItems(await (await driveGet(folderPage(folderId, pageToken), token)).json());
    found.push(...page.items);
    pageToken = page.next;
  } while (pageToken);
  return found;
}

export async function downloadItem(token: string, item: DriveItem): Promise<ArrayBuffer> {
  const url = new URL(`${DRIVE_FILES_URL}/${encodeURIComponent(driveId(item.id))}`);
  url.search = new URLSearchParams({ alt: "media", supportsAllDrives: "true" }).toString();
  return (await driveGet(url, token)).arrayBuffer();
}
