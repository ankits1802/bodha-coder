import type { PracticeRole, Role, StaffRole, User } from "@/lib/api/types";
import { ACCOUNT_PATH, INBOX_PATH, MY_NOTES_PATH, organizationPath } from "@/lib/paths";

export type SessionUser = Pick<User, "role" | "billing_only" | "organizations">;

export const PLAN_PATH = "/settings/plan";

export const STAFF_ROLES: readonly StaffRole[] = ["admin", "coder", "cdi", "compliance", "biller", "viewer"];
export const PROVIDER_ROLE = "provider" satisfies PracticeRole;
export const PRACTICE_ROLES: readonly PracticeRole[] = [...STAFF_ROLES, PROVIDER_ROLE];
const PROVIDERS: readonly Role[] = [PROVIDER_ROLE];
const HQ: readonly Role[] = ["hq"];
const ADMINS: readonly Role[] = ["admin"];
const NOTE_KEEPERS: readonly Role[] = ["admin", "coder"];
const NOTE_READERS: readonly Role[] = ["admin", "coder", "cdi", "compliance", "biller"];
const INBOX_READERS: readonly Role[] = [...NOTE_READERS, PROVIDER_ROLE];
const DECIDERS: readonly Role[] = ["admin", "coder", "cdi", "compliance"];
const APPROVERS: readonly Role[] = ["admin", "coder", "compliance"];
const ASKERS: readonly Role[] = ["admin", "coder", "cdi"];
const ASSIGNERS: readonly Role[] = ["admin", "coder", "cdi"];
const COMPLIANCE: readonly Role[] = ["admin", "compliance"];
const AUDITORS: readonly Role[] = APPROVERS;
const BILLERS: readonly Role[] = ["admin", "biller"];
const PAYER_SETTERS: readonly Role[] = ["admin", "coder", "biller"];
const INSIGHT_READERS: readonly Role[] = ["admin", "compliance", "viewer"];

export type Area =
  | "today"
  | "inbox"
  | "upload"
  | "queue"
  | "audit"
  | "auditReview"
  | "visitLevels"
  | "compliance"
  | "billing"
  | "insights"
  | "settings"
  | "setup"
  | "team"
  | "plan"
  | "security"
  | "accessLog"
  | "usage"
  | "account"
  | "help"
  | "myNotes"
  | "hq";

export type Action =
  | "decide"
  | "approve"
  | "ask"
  | "complianceDecision"
  | "retry"
  | "flag"
  | "manageNotes"
  | "voidAnyNote"
  | "voidBatch"
  | "restoreNote"
  | "readAccessLog"
  | "manageSecurity"
  | "assign"
  | "assignAnyone"
  | "search"
  | "sign"
  | "setPayer";

const AREA_ROLES: Record<Area, readonly Role[]> = {
  today: STAFF_ROLES,
  inbox: INBOX_READERS,
  upload: STAFF_ROLES,
  queue: NOTE_READERS,
  audit: AUDITORS,
  auditReview: APPROVERS,
  visitLevels: COMPLIANCE,
  compliance: COMPLIANCE,
  billing: BILLERS,
  insights: INSIGHT_READERS,
  settings: ADMINS,
  setup: ADMINS,
  team: ADMINS,
  plan: ADMINS,
  security: ADMINS,
  accessLog: COMPLIANCE,
  usage: ADMINS,
  account: [...PRACTICE_ROLES, "organization", "invitee"],
  help: STAFF_ROLES,
  myNotes: PROVIDERS,
  hq: HQ,
};

const ACTION_ROLES: Record<Action, readonly Role[]> = {
  decide: DECIDERS,
  approve: APPROVERS,
  ask: ASKERS,
  complianceDecision: COMPLIANCE,
  retry: NOTE_KEEPERS,
  flag: DECIDERS,
  manageNotes: NOTE_KEEPERS,
  voidAnyNote: ADMINS,
  voidBatch: ADMINS,
  restoreNote: ADMINS,
  readAccessLog: COMPLIANCE,
  manageSecurity: ADMINS,
  assign: ASSIGNERS,
  assignAnyone: ADMINS,
  search: NOTE_READERS,
  sign: DECIDERS,
  setPayer: PAYER_SETTERS,
};

export function canUse(role: Role | null | undefined, area: Area): boolean {
  return role != null && AREA_ROLES[area].includes(role);
}

export function canDo(role: Role | null | undefined, action: Action): boolean {
  return role != null && ACTION_ROLES[action].includes(role);
}

const BILLING_ONLY_AREAS: readonly Area[] = ["settings", "plan"];

export function canReach(user: SessionUser | null | undefined, area: Area): boolean {
  if (user == null || !canUse(user.role, area)) return false;
  return !user.billing_only || BILLING_ONLY_AREAS.includes(area);
}

export function reachableHref(user: SessionUser | null | undefined, area: Area, href: string): string | null {
  return canReach(user, area) ? href : null;
}

export function canSearch(user: SessionUser | null | undefined): boolean {
  return user != null && !user.billing_only && canDo(user.role, "search");
}

export function canSearchPlatform(user: SessionUser | null | undefined): boolean {
  return user != null && canUse(user.role, "hq");
}

export function isOrganizationAdmin(user: SessionUser | null | undefined, organizationId: string): boolean {
  return user?.organizations?.some((choice) => choice.id === organizationId) ?? false;
}

export function isOrganizationOnly(user: SessionUser): boolean {
  return user.role === "organization";
}

export function isInvitee(user: SessionUser): boolean {
  return user.role === "invitee";
}

export function hasNoPractice(user: SessionUser): boolean {
  return isOrganizationOnly(user) || isInvitee(user);
}

export function isProvider(user: SessionUser | null | undefined): boolean {
  return user?.role === PROVIDER_ROLE;
}

export function hasTour(user: SessionUser): boolean {
  return !user.billing_only && !isProvider(user) && !isInvitee(user);
}

function isWithin(base: string, pathname: string): boolean {
  return pathname === base || pathname.startsWith(`${base}/`);
}

const PROVIDER_PATHS: readonly string[] = [MY_NOTES_PATH, INBOX_PATH, ACCOUNT_PATH];

export function canOpenPath(user: SessionUser, pathname: string): boolean {
  const organizations = user.organizations ?? [];
  const inOrganization = organizations.some((choice) => isWithin(organizationPath(choice.id), pathname));
  if (isInvitee(user)) return pathname === ACCOUNT_PATH;
  if (isOrganizationOnly(user)) return pathname === ACCOUNT_PATH || inOrganization;
  if (user.billing_only) return pathname === PLAN_PATH || organizations.some((choice) => pathname === organizationPath(choice.id, "plan"));
  if (isProvider(user)) return inOrganization || PROVIDER_PATHS.some((base) => isWithin(base, pathname));
  return true;
}

const HOMES: Partial<Record<Role, string>> = { hq: "/hq", biller: "/billing", compliance: "/compliance" };

export function homeFor(user: SessionUser): string {
  const paying = user.organizations?.[0];
  if (isInvitee(user)) return ACCOUNT_PATH;
  if (isOrganizationOnly(user) && paying) return organizationPath(paying.id);
  if (user.billing_only && user.role !== "admin" && paying) return organizationPath(paying.id, "plan");
  if (user.billing_only) return PLAN_PATH;
  if (isProvider(user)) return MY_NOTES_PATH;
  return HOMES[user.role] ?? "/today";
}

export const HQ_IDLE_MINUTES = 10_080;

export function idleMinutesFor(role: Role, practiceIdleMinutes: number | null | undefined): number {
  if (role === "hq" || practiceIdleMinutes == null) return HQ_IDLE_MINUTES;
  return practiceIdleMinutes;
}
