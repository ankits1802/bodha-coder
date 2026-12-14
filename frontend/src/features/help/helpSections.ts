import type { Role } from "@/lib/api/types";
import { canDo, canUse } from "@/lib/roles";
import type { HelpSectionKey } from "./strings";

const SECTION_ORDER: readonly HelpSectionKey[] = [
  "upload",
  "review",
  "tabs",
  "ask",
  "compliance",
  "audit",
  "auditReview",
  "visitLevels",
  "billing",
  "security",
  "appearance",
  "shortcuts",
];

const VISIBLE: Record<HelpSectionKey, (role: Role) => boolean> = {
  upload: (role) => canUse(role, "upload"),
  review: (role) => canUse(role, "queue"),
  tabs: (role) => canUse(role, "queue"),
  ask: (role) => canDo(role, "ask"),
  compliance: (role) => canUse(role, "compliance"),
  audit: (role) => canUse(role, "audit"),
  auditReview: (role) => canUse(role, "auditReview") && !canUse(role, "audit"),
  visitLevels: (role) => canUse(role, "visitLevels"),
  billing: (role) => canUse(role, "billing"),
  security: () => true,
  appearance: () => true,
  shortcuts: () => true,
};

export function helpSectionsFor(role: Role): HelpSectionKey[] {
  return SECTION_ORDER.filter((key) => VISIBLE[key](role));
}
