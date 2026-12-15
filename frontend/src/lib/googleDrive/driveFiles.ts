import { DOCX_TYPE } from "@/lib/noteFiles";
import { GOOGLE_DOC_TYPE, type DriveItem } from "./googlePicker";

export const DRIVE_FILES_URL = "https://www.googleapis.com/drive/v3/files";
const DRIVE_ID = /^[A-Za-z0-9_-]+$/;
const FORBIDDEN = 403;
const TOO_MANY_REQUESTS = 429;
const RATE_LIMIT_REASONS: ReadonlySet<string> = new Set(["userRateLimitExceeded", "rateLimitExceeded"]);

export class DriveRequestError extends Error {
  constructor(
    readonly status: number,
    readonly rateLimited: boolean,
  ) {
    super(`Google Drive answered ${status}`);
    this.name = "DriveRequestError";
  }
}

function driveId(id: string): string {
  if (!DRIVE_ID.test(id)) throw new Error(`"${id}" is not a Google Drive id`);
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

async function isRateLimited(response: Response): Promise<boolean> {
  if (response.status === TOO_MANY_REQUESTS) return true;
  if (response.status !== FORBIDDEN) return false;
  return errorReasons(parsedBody(await response.text())).some((reason) => RATE_LIMIT_REASONS.has(reason));
}

async function driveGet(url: URL, token: string): Promise<Response> {
  const response = await fetch(url, {
    headers: { Authorization: `Bearer ${token}` },
    cache: "no-store",
    credentials: "omit",
    referrerPolicy: "no-referrer",
  });
  if (!response.ok) throw new DriveRequestError(response.status, await isRateLimited(response));
  return response;
}

function itemUrl(item: DriveItem): URL {
  const file = `${DRIVE_FILES_URL}/${encodeURIComponent(driveId(item.id))}`;
  if (item.mimeType === GOOGLE_DOC_TYPE) {
    const url = new URL(`${file}/export`);
    url.search = new URLSearchParams({ mimeType: DOCX_TYPE }).toString();
    return url;
  }
  const url = new URL(file);
  url.search = new URLSearchParams({ alt: "media", supportsAllDrives: "true" }).toString();
  return url;
}

export async function downloadItem(token: string, item: DriveItem): Promise<ArrayBuffer> {
  return (await driveGet(itemUrl(item), token)).arrayBuffer();
}
