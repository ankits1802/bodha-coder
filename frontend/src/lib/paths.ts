import { placeParams, unpaged, type QueuePlace } from "./queuePlace";

export const ACCOUNT_PATH = "/account";
export const APPEARANCE_PATH = `${ACCOUNT_PATH}#appearance`;
export const NEW_PRACTICE_PATH = "/practices/new";
export const INVITATIONS_PATH = `${ACCOUNT_PATH}#invitations`;
export const HQ_APPEARANCE_PATH = "/hq/security#appearance";
export const SETUP_PATH = "/settings/setup";
export const TEAM_PATH = "/settings/team";
export const SECURITY_SETTINGS_PATH = "/settings/security";
export const ACCESS_LOG_PATH = "/insights/access-log";
export const USAGE_PATH = "/insights/usage";
export const COMPLIANCE_PATH = "/compliance";
export const BILLING_PATH = "/billing";
export const HISTORY_OPEN = "1";
export const ORGANIZATIONS_PATH = "/organizations";
export const MY_NOTES_PATH = "/my-notes";
export const INBOX_PATH = "/inbox";
export const AUDIT_PATH = "/audit";
export const NEW_AUDIT_PATH = `${AUDIT_PATH}/new`;
export const VISIT_LEVELS_PATH = "/insights/visit-levels";

export function auditPath(projectId: string): string {
  return `${AUDIT_PATH}/${encodeURIComponent(projectId)}`;
}

export function auditRulesPath(projectId: string): string {
  return `${auditPath(projectId)}/rules`;
}

export function auditUploadPath(projectId: string): string {
  return `${auditPath(projectId)}/upload`;
}

export const QUEUE_PATH = "/queue";
export const PROJECT_PARAM = "project";
export const BATCH_PARAM = "batch";
export const EARLIER_BATCH = "earlier";
export const FOLDERS_PARAM = "folders";
export const FOLDER_PARAM = "folder";

export interface QueueBatchView {
  lane?: string | null;
  reason?: string | null;
  project?: string | null;
  folders?: string | null;
  batch?: string | null;
  place?: QueuePlace;
}

function queueViewQuery(view: QueueBatchView): URLSearchParams {
  const query = new URLSearchParams();
  if (view.lane) query.set("lane", view.lane);
  if (view.reason) query.set("reason", view.reason);
  if (view.project) query.set(PROJECT_PARAM, view.project);
  if (view.folders) query.set(FOLDERS_PARAM, view.folders);
  if (view.batch) query.set(BATCH_PARAM, view.batch);
  for (const [key, value] of Object.entries(view.place ? placeParams(unpaged(view.place)) : {})) {
    if (value) query.set(key, value);
  }
  return query;
}

export function queueBatchPath(batchId: string | null, view: QueueBatchView = {}): string {
  const query = queueViewQuery(view);
  query.set(BATCH_PARAM, batchId ?? EARLIER_BATCH);
  return `${QUEUE_PATH}?${query.toString()}`;
}

export function queueFolderPath(folderId: string, view: QueueBatchView = {}): string {
  const query = queueViewQuery(view);
  query.set(FOLDER_PARAM, folderId);
  return `${QUEUE_PATH}?${query.toString()}`;
}

export type ProjectQueueView = { lane?: string; group?: string };

export function projectQueuePath(projectId: string, view: ProjectQueueView = {}): string {
  const query = new URLSearchParams({ [PROJECT_PARAM]: projectId });
  if (view.lane) query.set("lane", view.lane);
  if (view.group) query.set("group", view.group);
  return `${QUEUE_PATH}?${query.toString()}`;
}

export function myNotePath(noteId: string): string {
  return `${MY_NOTES_PATH}/${encodeURIComponent(noteId)}`;
}

export type OrganizationTab = "insights" | "plan" | "domains" | "sign-in";

export function organizationPath(organizationId: string, tab?: OrganizationTab): string {
  const base = `${ORGANIZATIONS_PATH}/${encodeURIComponent(organizationId)}`;
  return tab ? `${base}/${tab}` : base;
}

export function notePath(noteId: string): string {
  return `/notes/${encodeURIComponent(noteId)}`;
}

export function noteHistoryPath(noteId: string): string {
  return `${notePath(noteId)}?${new URLSearchParams({ history: HISTORY_OPEN }).toString()}`;
}

export const ASK_PARAM = "ask";
export const ASK_OPEN = "1";

export function complianceAskPath(noteId: string): string {
  return `${notePath(noteId)}?${new URLSearchParams({ lane: "compliance", [ASK_PARAM]: ASK_OPEN }).toString()}`;
}

const SETUP_OPENS = ["addProvider", "importProviders", "addPayer"] as const;

export type SetupOpen = (typeof SETUP_OPENS)[number];

export function isSetupOpen(value: string | null): value is SetupOpen {
  return value !== null && (SETUP_OPENS as readonly string[]).includes(value);
}

export function setupSectionPath(section: string, open?: SetupOpen): string {
  const query = new URLSearchParams({ section });
  if (open) query.set("open", open);
  return `${SETUP_PATH}?${query.toString()}`;
}

export interface DayRange {
  start: string;
  end: string;
}

export function accessLogPath(userId: string, range: DayRange): string {
  return `${ACCESS_LOG_PATH}?${new URLSearchParams({ user: userId, start: range.start, end: range.end }).toString()}`;
}

const SAME_SITE_PATH = /^\/(?![/\\])[A-Za-z0-9\-._~!$&'()*+,;=:@%/?]*$/;
const NEXT_PATH_LENGTH = 512;
const NOT_A_PAGE = ["/api/", "/sign-in"];

export function sameSitePath(value: string | null | undefined): string | null {
  if (!value || value.length > NEXT_PATH_LENGTH || !SAME_SITE_PATH.test(value)) return null;
  return NOT_A_PAGE.some((prefix) => value.startsWith(prefix)) ? null : value;
}
