"use client";

import { ChecksEditor } from "@/components/shared/practice-checks/ChecksEditor";
import { useLockedChecks } from "@/components/shared/practice-checks/useLockedChecks";
import { saveChecks } from "@/lib/api/practice";
import type { Checks } from "@/lib/api/types";

interface ChecksPanelProps {
  checks: Checks;
  onSaved: () => void;
}

export function ChecksPanel({ checks, onSaved }: ChecksPanelProps) {
  return <ChecksEditor checks={checks} locked={useLockedChecks()} save={saveChecks} onSaved={onSaved} />;
}
