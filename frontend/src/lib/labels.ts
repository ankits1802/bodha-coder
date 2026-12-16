import type { Channel, Lane, LaneReason, LevelGroup, MemberStatus, Plan, PracticeStatus, ProviderReason, ReturnReason, Role, ServiceTier, ServiceUsage } from "@/lib/api/types";

export const ROLE_LABELS: Record<Role, string> = {
  hq: "Platform admin",
  admin: "Admin",
  coder: "Coder",
  cdi: "CDI specialist",
  compliance: "Compliance",
  biller: "Biller",
  viewer: "Viewer",
  provider: "Provider",
  organization: "Organization admin",
  invitee: "Invited",
};

export const LEVEL_GROUPS: readonly LevelGroup[] = ["level_correct", "billed_lower", "billed_higher"];

export const LEVEL_GROUP_LABELS: Record<LevelGroup, string> = {
  level_correct: "Level correct",
  billed_lower: "Billed lower",
  billed_higher: "Billed higher",
};


export function isLevelGroup(value: string | null): value is LevelGroup {
  return value !== null && (LEVEL_GROUPS as readonly string[]).includes(value);
}

export const LANE_LABELS: Record<Lane, string> = {
  approve: "Ready to approve",
  coder: "Needs a coder",
  provider: "Waiting on provider",
  compliance: "Compliance",
};

export const LANE_ORDER: readonly Lane[] = ["approve", "coder", "provider", "compliance"];

const LANE_REASONS: Record<LaneReason, true> = {
  flagged: true,
  levels_too_high: true,
  audit_risk: true,
  waiting_on_provider: true,
  code_changes: true,
  questions: true,
  matches: true,
  returned: true,
  same_visit: true,
};

export function isLane(value: string | null): value is Lane {
  return value !== null && (LANE_ORDER as readonly string[]).includes(value);
}

export function isLaneReason(value: string | null): value is LaneReason {
  return value !== null && Object.hasOwn(LANE_REASONS, value);
}

export const PROVIDER_REASON_LABELS: Record<ProviderReason, string> = {
  questions: "Questions to send",
  waiting_on_provider: "Waiting on provider",
};

export type LaneViewKey = Exclude<Lane, "provider"> | ProviderReason;

export interface LaneView {
  key: LaneViewKey;
  lane: Lane;
  reason: ProviderReason | null;
  label: string;
}

export const LANE_VIEWS: readonly LaneView[] = [
  { key: "approve", lane: "approve", reason: null, label: LANE_LABELS.approve },
  { key: "coder", lane: "coder", reason: null, label: LANE_LABELS.coder },
  { key: "questions", lane: "provider", reason: "questions", label: PROVIDER_REASON_LABELS.questions },
  { key: "waiting_on_provider", lane: "provider", reason: "waiting_on_provider", label: PROVIDER_REASON_LABELS.waiting_on_provider },
  { key: "compliance", lane: "compliance", reason: null, label: LANE_LABELS.compliance },
];

export const RETURN_REASON_LABELS: Record<ReturnReason, string> = {
  level_not_supported: "Level not supported",
  documentation_missing: "Documentation missing",
  coding_error: "Coding error",
  ask_provider: "Ask the provider",
  payer_policy: "Payor policy",
  other: "Other",
};

export function isReturnReason(value: unknown): value is ReturnReason {
  return typeof value === "string" && Object.hasOwn(RETURN_REASON_LABELS, value);
}

export const CHANNEL_LABELS: Record<Channel, string> = {
  email: "Email",
  sms: "Text message",
};

export const MEMBER_STATUS_LABELS: Record<MemberStatus, string> = {
  invited: "Invited",
  active: "Active",
  blocked: "Blocked",
};

export const PLAN_LABELS: Record<Plan, string> = {
  trial: "Trial",
  per_chart: "Per chart",
  enterprise: "Enterprise",
};

export const SERVICE_TIER_LABELS: Record<ServiceTier, string> = {
  coding: "Coding",
  complete: "Complete",
};

export function serviceLabel(service: Pick<ServiceUsage, "tier" | "enterprise">): string {
  return service.enterprise ? PLAN_LABELS.enterprise : SERVICE_TIER_LABELS[service.tier];
}

export const PRACTICE_STATUS_LABELS: Record<PracticeStatus, string> = {
  trial: "Trial",
  active: "Active",
  ended: "Ended",
  blocked: "Blocked",
  closed: "Closed",
  purged: "Purged",
};

export const VISIT_TYPES = [
  "Established patient",
  "New patient",
  "Initial visit",
  "Subsequent visit",
  "Discharge",
  "Consultation",
  "Admitted and discharged the same day",
] as const;

export const MDM_ELEMENT_LABELS = {
  problems: "Number and Complexity of Problems Addressed",
  data: "Amount and/or Complexity of Data to be Reviewed and Analyzed",
  risk: "Risk of Complications and/or Morbidity or Mortality of Patient Management",
  time: "Time",
} as const;
