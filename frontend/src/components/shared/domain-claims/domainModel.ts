import type { SelectOption } from "@/components/ui/Select";
import type { AdminMailbox, DomainJoinMode, StaffRole } from "@/lib/api/types";
import { ROLE_LABELS } from "@/lib/labels";
import { STAFF_ROLES } from "@/lib/roles";
import { DOMAIN_TEXT } from "./strings";

export interface PracticeOption {
  id: string;
  name: string;
}

export const ADMIN_MAILBOXES: readonly AdminMailbox[] = ["admin", "administrator", "hostmaster", "postmaster", "webmaster"];
export const JOIN_MODES: readonly DomainJoinMode[] = ["off", "request", "auto"];
export const DEFAULT_JOIN_ROLE: StaffRole = "viewer";

export const MAILBOX_OPTIONS: readonly SelectOption<AdminMailbox>[] = ADMIN_MAILBOXES.map((mailbox) => ({
  value: mailbox,
  label: DOMAIN_TEXT.mailboxes[mailbox],
}));

export const MODE_OPTIONS: readonly SelectOption<DomainJoinMode>[] = JOIN_MODES.map((mode) => ({
  value: mode,
  label: DOMAIN_TEXT.modes[mode],
}));

export const AUTO_ROLE_OPTIONS: readonly SelectOption<StaffRole>[] = STAFF_ROLES.filter((role) => role !== "admin").map((role) => ({
  value: role,
  label: ROLE_LABELS[role],
}));

export function joinRoleFor(mode: DomainJoinMode, role: StaffRole): StaffRole {
  return mode === "auto" && role === "admin" ? DEFAULT_JOIN_ROLE : role;
}
