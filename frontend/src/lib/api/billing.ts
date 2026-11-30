import { request, requestFile, type DownloadedFile } from "./client";
import type { BillingList, BillingShow, ClaimLinesFormat, ExportPage, InsightDays, Insights, ProviderMonth } from "./types";

export function getBilling(show: BillingShow, offset: number): Promise<BillingList> {
  return request<BillingList>("/api/billing", { query: { show, offset } });
}

export function getInsights(days: InsightDays): Promise<Insights> {
  return request<Insights>("/api/insights", { query: { days } });
}

export function getProviderMonth(month: string): Promise<ProviderMonth> {
  return request<ProviderMonth>("/api/insights/providers", { query: { month } });
}

export function getExports(offset: number): Promise<ExportPage> {
  return request<ExportPage>("/api/billing/exports", { query: { offset } });
}

export function downloadExport(exportId: string): Promise<DownloadedFile> {
  return requestFile(`/api/billing/exports/${encodeURIComponent(exportId)}/file`);
}

export function downloadClaimLines(format: ClaimLinesFormat): Promise<DownloadedFile> {
  return requestFile("/api/billing/claim-lines", { method: "POST", body: { format } });
}
