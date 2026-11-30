import { Toggle } from "@/components/ui/Toggle";
import type { CheckKey, Checks } from "@/lib/api/types";
import { SERVICE_TIER_LABELS } from "@/lib/labels";
import { CHECK_ORDER, type LockedChecks } from "./checkList";
import { CHECK_TEXT } from "./strings";

interface CheckTogglesProps {
  checks: Checks;
  locked?: LockedChecks;
  onChange: (key: CheckKey, on: boolean) => void;
}

export function CheckToggles({ checks, locked = {}, onChange }: CheckTogglesProps) {
  return (
    <ul className="m-0 list-none p-0">
      {CHECK_ORDER.map((key) => {
        const tier = locked[key];
        return (
          <li key={key} className="flex h-12 items-center justify-between gap-3 border-t border-hairline px-4 text-body">
            <span aria-hidden="true" className={tier ? "text-secondary" : undefined}>
              {CHECK_TEXT.labels[key]}
            </span>
            <span className="flex items-center gap-2.5">
              {tier ? (
                <span className="rounded-chip bg-chip px-1.5 py-px text-micro font-semibold text-label-soft">{SERVICE_TIER_LABELS[tier]}</span>
              ) : null}
              <Toggle
                label={tier ? CHECK_TEXT.lockedLabel(CHECK_TEXT.labels[key], SERVICE_TIER_LABELS[tier]) : CHECK_TEXT.labels[key]}
                checked={tier ? false : (checks[key] ?? false)}
                disabled={tier !== undefined}
                onChange={(on) => onChange(key, on)}
              />
            </span>
          </li>
        );
      })}
    </ul>
  );
}
