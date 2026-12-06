import { ApiError, UserFacingError } from "@/lib/api/errors";
import { UPLOAD_TEXT } from "./strings";

const REFUSED_FILE = 422;
const TOO_LARGE = 413;

export function isRefusal(error: unknown): boolean {
  return error instanceof ApiError && (error.status === REFUSED_FILE || error.status === TOO_LARGE);
}

export function namedRefusal(error: unknown, files: readonly File[]): unknown {
  const [only] = files;
  if (!(error instanceof ApiError) || error.status !== TOO_LARGE || !only || files.length > 1) return error;
  return new UserFacingError(UPLOAD_TEXT.files.tooLarge(only.name));
}
