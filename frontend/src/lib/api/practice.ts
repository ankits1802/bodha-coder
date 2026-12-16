import { request, requestFile, requestNothing, type DownloadedFile } from "./client";
import type {
  AccessLogFilters,
  AccessLogPage,
  Checks,
  Created,
  ImportedProviders,
  MipsChoice,
  MipsOverview,
  PayerInput,
  PracticeMeasure,
  PracticeMeasureInput,
  PracticeSetup,
  ProjectRules,
  ProviderInput,
  ProviderRemoval,
  RepeatVisits,
  RepeatVisitsInput,
  ReviewSettings,
  RuleDraft,
  RuleParams,
  SecuritySettings,
  SetupSectionKey,
} from "./types";

export function getSetup(): Promise<PracticeSetup> {
  return request<PracticeSetup>("/api/practice/setup");
}

export function saveSetupSection(section: SetupSectionKey, values: Record<string, string>): Promise<void> {
  return requestNothing(`/api/practice/setup/${encodeURIComponent(section)}`, { method: "PUT", body: { values } });
}

export function saveChecks(checks: Checks): Promise<void> {
  return requestNothing("/api/practice/checks", { method: "PUT", body: { checks } });
}

export function saveSecurity(settings: SecuritySettings): Promise<void> {
  return requestNothing("/api/practice/security", { method: "PUT", body: settings });
}

export function dismissFirstRun(): Promise<void> {
  return requestNothing("/api/practice/first-run/dismissed", { method: "PUT" });
}

export function saveReviewSettings(settings: ReviewSettings): Promise<ReviewSettings> {
  return request<ReviewSettings>("/api/practice/review-settings", { method: "PUT", body: settings });
}

const REPEAT_VISITS = "/api/practice/repeat-visits";

export function getRepeatVisits(): Promise<RepeatVisits> {
  return request<RepeatVisits>(REPEAT_VISITS);
}

export function saveRepeatVisits(settings: RepeatVisitsInput): Promise<RepeatVisits> {
  return request<RepeatVisits>(REPEAT_VISITS, { method: "PUT", body: settings });
}

const PRACTICE_RULES = "/api/practice/rules";

function practiceRulePath(ruleId: string): string {
  return `${PRACTICE_RULES}/${encodeURIComponent(ruleId)}`;
}

export function getPracticeRules(): Promise<ProjectRules> {
  return request<ProjectRules>(PRACTICE_RULES);
}

export function draftPracticeRules(text: string): Promise<RuleDraft> {
  return request<RuleDraft>(`${PRACTICE_RULES}/draft`, { body: { text } });
}

export function approvePracticeRule(ruleId: string): Promise<ProjectRules> {
  return request<ProjectRules>(`${practiceRulePath(ruleId)}/approve`, { method: "POST" });
}

export function editPracticeRule(ruleId: string, params: RuleParams): Promise<ProjectRules> {
  return request<ProjectRules>(practiceRulePath(ruleId), { method: "PUT", body: params });
}

export function removePracticeRule(ruleId: string): Promise<ProjectRules> {
  return request<ProjectRules>(practiceRulePath(ruleId), { method: "DELETE" });
}

export function addProvider(provider: ProviderInput): Promise<Created> {
  return request<Created>("/api/providers", { body: provider });
}

export function editProvider(providerId: string, provider: ProviderInput): Promise<void> {
  return requestNothing(`/api/providers/${encodeURIComponent(providerId)}`, { method: "PUT", body: provider });
}

export function removeProvider(providerId: string): Promise<ProviderRemoval> {
  return request<ProviderRemoval>(`/api/providers/${encodeURIComponent(providerId)}`, { method: "DELETE" });
}

function signInPath(providerId: string): string {
  return `/api/providers/${encodeURIComponent(providerId)}/sign-in`;
}

export function inviteProviderToSignIn(providerId: string): Promise<void> {
  return requestNothing(signInPath(providerId), { method: "POST" });
}

export function resendProviderInvite(providerId: string): Promise<void> {
  return requestNothing(`${signInPath(providerId)}/resend`, { method: "POST" });
}

export function resetProviderTwoStep(providerId: string): Promise<void> {
  return requestNothing(`${signInPath(providerId)}/reset-two-step`, { method: "POST" });
}

export function removeProviderSignIn(providerId: string): Promise<void> {
  return requestNothing(signInPath(providerId), { method: "DELETE" });
}

export function importProviders(csv: string): Promise<ImportedProviders> {
  return request<ImportedProviders>("/api/providers/import", { body: { csv } });
}

export function getMips(): Promise<MipsOverview> {
  return request<MipsOverview>("/api/mips");
}

export function saveMips(measureIds: string[], expectedMeasureIds: string[]): Promise<MipsChoice> {
  return request<MipsChoice>("/api/mips", {
    method: "PUT",
    body: { measure_ids: measureIds, expected_measure_ids: expectedMeasureIds },
  });
}

const measurePath = (key: string, suffix = ""): string =>
  `/api/mips/practice-measures/${encodeURIComponent(key)}${suffix}`;

export function addPracticeMeasure(measure: PracticeMeasureInput): Promise<PracticeMeasure> {
  return request<PracticeMeasure>("/api/mips/practice-measures", { body: measure });
}

export function changePracticeMeasure(
  key: string,
  measure: PracticeMeasureInput,
  expectedVersion: number,
): Promise<PracticeMeasure> {
  return request<PracticeMeasure>(measurePath(key), {
    method: "PUT",
    body: { ...measure, expected_version: expectedVersion },
  });
}

export function retirePracticeMeasure(key: string, expectedVersion: number): Promise<void> {
  return requestNothing(measurePath(key, "/retire"), { body: { expected_version: expectedVersion } });
}

export function getAccessLog(filters: AccessLogFilters, offset: number): Promise<AccessLogPage> {
  return request<AccessLogPage>("/api/access-log/search", { body: { ...filters, offset } });
}

export function exportAccessLog(filters: AccessLogFilters): Promise<DownloadedFile> {
  return requestFile("/api/access-log/export", { method: "POST", body: filters });
}

const payerPath = (payerId: string): string => `/api/practice/payers/${encodeURIComponent(payerId)}`;

export function addPayer(payer: PayerInput): Promise<Created> {
  return request<Created>("/api/practice/payers", { body: payer });
}

export function changePayer(payerId: string, payer: PayerInput): Promise<void> {
  return requestNothing(payerPath(payerId), { method: "PUT", body: payer });
}

export function removePayer(payerId: string): Promise<void> {
  return requestNothing(payerPath(payerId), { method: "DELETE" });
}
