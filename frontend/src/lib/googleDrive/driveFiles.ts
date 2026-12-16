import { DOCX_TYPE } from "@/lib/noteFiles";
import { GOOGLE_DOC_TYPE, isDriveId, sizeOf, textOf, type DriveItem } from "./driveItem";
import type { TokenSource } from "./driveTokens";

export const DRIVE_FILES_URL = "https://www.googleapis.com/drive/v3/files";
const LIST_FIELDS = "nextPageToken,incompleteSearch,files(id,name,mimeType,size)";
const PLACE_FIELDS = "driveId";
const PAGE_SIZE = "1000";
const UNAUTHORIZED = 401;
const FORBIDDEN = 403;
const TOO_MANY_REQUESTS = 429;
const RATE_LIMIT_REASONS: ReadonlySet<string> = new Set(["userRateLimitExceeded", "rateLimitExceeded"]);
const EXPORT_LIMIT_REASON = "exportSizeLimitExceeded";

export interface DrivePage {
  items: DriveItem[];
  next: string | null;
  incomplete: boolean;
}

export interface DriveFolder {
  id: string;
  sharedDrive: string | null;
}

export class DriveRequestError extends Error {
  constructor(
    readonly status: number,
    readonly rateLimited: boolean,
    readonly exportTooLarge: boolean = false,
  ) {
    super(`Google Drive answered ${status}`);
    this.name = "DriveRequestError";
  }
}

function driveId(id: string): string {
  if (!isDriveId(id)) throw new Error(`"${id}" is not a Google Drive id`);
  return id;
}

function parsedBody(text: string): unknown {
  try {
    return JSON.parse(text);
  } catch {
    return null;
  }
}

function errorReasons(body: unknown): string[] {
  const errors = (body as { error?: { errors?: unknown } } | null)?.error?.errors;
  if (!Array.isArray(errors)) return [];
  return errors.map((entry) => (entry as { reason?: unknown } | null)?.reason).filter((reason): reason is string => typeof reason === "string");
}

async function requestError(response: Response): Promise<DriveRequestError> {
  const reasons = response.status === FORBIDDEN ? errorReasons(parsedBody(await response.text())) : [];
  const rateLimited = response.status === TOO_MANY_REQUESTS || reasons.some((reason) => RATE_LIMIT_REASONS.has(reason));
  return new DriveRequestError(response.status, rateLimited, reasons.includes(EXPORT_LIMIT_REASON));
}

async function driveGet(url: URL, token: string, signal?: AbortSignal): Promise<Response> {
  const response = await fetch(url, {
    headers: { Authorization: `Bearer ${token}` },
    cache: "no-store",
    credentials: "omit",
    referrerPolicy: "no-referrer",
    ...(signal ? { signal } : {}),
  });
  if (!response.ok) throw await requestError(response);
  return response;
}

async function authorizedGet(url: URL, tokens: TokenSource, signal?: AbortSignal): Promise<Response> {
  const token = await tokens.token();
  try {
    return await driveGet(url, token, signal);
  } catch (error) {
    if (!(error instanceof DriveRequestError) || error.status !== UNAUTHORIZED) throw error;
    tokens.forget(token);
    return driveGet(url, await tokens.token(), signal);
  }
}

function withSearch(address: string, params: Record<string, string>): URL {
  const url = new URL(address);
  url.search = new URLSearchParams(params).toString();
  return url;
}

function itemUrl(item: DriveItem): URL {
  const file = `${DRIVE_FILES_URL}/${encodeURIComponent(driveId(item.id))}`;
  if (item.mimeType === GOOGLE_DOC_TYPE) return withSearch(`${file}/export`, { mimeType: DOCX_TYPE });
  return withSearch(file, { alt: "media", supportsAllDrives: "true" });
}

function corpusOf(folder: DriveFolder): Record<string, string> {
  if (folder.sharedDrive === null) return { corpora: "user" };
  return { corpora: "drive", driveId: driveId(folder.sharedDrive), includeItemsFromAllDrives: "true" };
}

export function folderPlaceUrl(folderId: string): URL {
  return withSearch(`${DRIVE_FILES_URL}/${encodeURIComponent(driveId(folderId))}`, { fields: PLACE_FIELDS, supportsAllDrives: "true" });
}

export function folderListUrl(folder: DriveFolder, pageToken: string | null): URL {
  const params: Record<string, string> = {
    q: `'${driveId(folder.id)}' in parents and trashed = false`,
    fields: LIST_FIELDS,
    pageSize: PAGE_SIZE,
    supportsAllDrives: "true",
    ...corpusOf(folder),
  };
  return withSearch(DRIVE_FILES_URL, pageToken ? { ...params, pageToken } : params);
}

function listedItem(file: unknown): DriveItem[] {
  const fields = (file ?? {}) as Record<string, unknown>;
  const id = textOf(fields.id);
  const name = textOf(fields.name);
  const mimeType = textOf(fields.mimeType);
  return id && name && mimeType ? [{ id, name, mimeType, sizeBytes: sizeOf(fields.size) }] : [];
}

export async function downloadItem(tokens: TokenSource, item: DriveItem, signal?: AbortSignal): Promise<ArrayBuffer> {
  return (await authorizedGet(itemUrl(item), tokens, signal)).arrayBuffer();
}

export async function folderPlace(tokens: TokenSource, folderId: string): Promise<DriveFolder> {
  const body = (await (await authorizedGet(folderPlaceUrl(folderId), tokens)).json()) as { driveId?: unknown } | null;
  return { id: folderId, sharedDrive: textOf(body?.driveId) };
}

export async function listPage(tokens: TokenSource, folder: DriveFolder, pageToken: string | null): Promise<DrivePage> {
  const body = (await (await authorizedGet(folderListUrl(folder, pageToken), tokens)).json()) as { files?: unknown; nextPageToken?: unknown; incompleteSearch?: unknown } | null;
  const files = Array.isArray(body?.files) ? body.files : [];
  return { items: files.flatMap(listedItem), next: textOf(body?.nextPageToken), incomplete: body?.incompleteSearch === true };
}
