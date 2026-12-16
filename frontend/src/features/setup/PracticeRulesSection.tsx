"use client";

import { RulesPanel } from "@/components/shared/project-rules/RulesEditor";
import { RULE_TEXT } from "@/components/shared/project-rules/strings";
import { usePracticeRules } from "@/components/shared/project-rules/useProjectRules";

export function PracticeRulesSection() {
  return <RulesPanel state={usePracticeRules()} title={RULE_TEXT.practice.title} counted={false} />;
}
