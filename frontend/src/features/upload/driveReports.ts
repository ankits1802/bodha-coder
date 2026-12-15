import { reportError } from "@/lib/errorReports/client";

const REPORT_PREFIX = "GoogleDrive";
const UNNAMED = "Error";
const NAMED_ERRORS: ReadonlySet<string> = new Set([
  "ApiError",
  "DriveRequestError",
  "GooglePickerError",
  "GoogleScriptError",
  "GoogleWindowError",
  "AbortError",
  "TypeError",
]);

function statusOf(error: unknown): number | null {
  const status = (error as { status?: unknown } | null)?.status;
  return typeof status === "number" && Number.isInteger(status) ? status : null;
}

export function failureKind(error: unknown): string {
  const name = error instanceof Error && NAMED_ERRORS.has(error.name) ? error.name : UNNAMED;
  const status = statusOf(error);
  return status === null ? name : `${name} ${status}`;
}

export function reportDriveFailures(errors: readonly unknown[]): void {
  for (const kind of new Set(errors.map(failureKind))) {
    const report = new Error(kind);
    report.name = `${REPORT_PREFIX} ${kind}`;
    reportError(report);
  }
}
