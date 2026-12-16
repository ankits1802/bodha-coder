import { AddPracticeRules, RulesPanel } from "../RulesPanel";
import { useProjectRules } from "../useProjectRules";

export function RulesEditor({ projectId }: { projectId: string }) {
  return <RulesPanel state={useProjectRules(projectId)} addLink={<AddPracticeRules />} />;
}
