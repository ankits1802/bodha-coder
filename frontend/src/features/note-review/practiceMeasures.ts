import type { Finding } from "@/lib/api/types";
import { recordValue, type MeasureStatus } from "./findings";

export interface PracticeMark {
  key: string;
  version: number;
  identifier: string | null;
}

const REPORTED_AS: Partial<Record<MeasureStatus, string>> = { met: "met", missing: "not-met" };

export function practiceMark(finding: Finding): PracticeMark | null {
  const mark = recordValue(finding.detail.practiceMeasure);
  if (!mark || typeof mark.key !== "string" || typeof mark.version !== "number") return null;
  return { key: mark.key, version: mark.version, identifier: typeof mark.identifier === "string" ? mark.identifier : null };
}

export function practiceReportCodes(finding: Finding, status: MeasureStatus | null): string[] {
  const role = status ? REPORTED_AS[status] : undefined;
  const reporting = recordValue(finding.detail.reportingCodes);
  if (!role || !reporting || !Array.isArray(reporting.codes)) return [];
  return reporting.codes.map(recordValue).flatMap((row) => (row?.role === role && typeof row.code === "string" ? [row.code] : []));
}
