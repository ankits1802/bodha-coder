const NONCE_BYTES = 16;
const NONCE_PATTERN = /^[A-Za-z0-9+/_-]+={0,2}$/;
const ORIGIN_PATTERN = /^https:\/\/[a-z0-9.-]+(?::\d+)?$/;
const GOOGLE_SCRIPT_SOURCES = ["https://apis.google.com", "https://accounts.google.com/gsi/client"] as const;
const GOOGLE_FRAME_SOURCES = ["https://docs.google.com", "https://accounts.google.com/gsi/"] as const;
const GOOGLE_CONNECT_SOURCES = ["https://www.googleapis.com", "https://accounts.google.com/gsi/"] as const;

export interface PolicyOptions {
  nonce: string;
  development: boolean;
  reportOrigin?: string | null;
}

export function createNonce(): string {
  const bytes = crypto.getRandomValues(new Uint8Array(NONCE_BYTES));
  return btoa(String.fromCharCode(...bytes));
}

export function contentSecurityPolicy({ nonce, development, reportOrigin = null }: PolicyOptions): string {
  if (!NONCE_PATTERN.test(nonce)) throw new Error(`Nonce "${nonce}" is not base64`);
  if (reportOrigin !== null && !ORIGIN_PATTERN.test(reportOrigin)) throw new Error(`Report origin "${reportOrigin}" is not an https origin`);
  return [
    "default-src 'self'",
    `script-src 'self' 'nonce-${nonce}' 'strict-dynamic' ${GOOGLE_SCRIPT_SOURCES.join(" ")}${development ? " 'unsafe-eval'" : ""}`,
    "worker-src 'self'",
    "style-src 'self' 'unsafe-inline'",
    "img-src 'self' data: blob:",
    "font-src 'self' data:",
    `frame-src 'self' ${GOOGLE_FRAME_SOURCES.join(" ")}`,
    `connect-src 'self' ${GOOGLE_CONNECT_SOURCES.join(" ")}${reportOrigin ? ` ${reportOrigin}` : ""}${development ? " ws: http://localhost:*" : ""}`,
    "frame-ancestors 'none'",
    "base-uri 'self'",
    "form-action 'self'",
    "object-src 'none'",
    ...(development ? [] : ["upgrade-insecure-requests"]),
  ].join("; ");
}
