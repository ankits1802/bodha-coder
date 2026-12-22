import type { ReactNode } from "react";
import { CheckTarget } from "@/components/ui/CheckTarget";
import { Disclosure } from "@/components/ui/Disclosure";
import { REVIEW_TEXT } from "../strings";
import { DECISION_TOGGLE } from "../useFindingFocus";
import { CURRENT_ROW } from "./FindingRow";

export interface FixCheck {
  included: boolean;
  busy: boolean;
  onToggle: (() => void) | null;
}

interface FixLineProps {
  rowKey: string;
  title: string;
  why: string | null;
  kind: string;
  marks?: ReactNode;
  muted: boolean;
  current?: boolean;
  check: FixCheck;
  actions?: ReactNode;
  footer?: ReactNode;
  children: ReactNode;
}

function LineCheck({ title, check }: { title: string; check: FixCheck }) {
  const { included, busy, onToggle } = check;
  const target = onToggle ? { [DECISION_TOGGLE]: "" } : {};
  return (
    <CheckTarget
      {...target}
      label={REVIEW_TEXT.fix.includeLabel(title)}
      spacing="mt-0.5"
      checked={included}
      disabled={onToggle === null}
      aria-busy={busy || undefined}
      onChange={() => {
        if (!busy) onToggle?.();
      }}
    />
  );
}

export function FixLine({ rowKey, title, why, kind, marks, muted, current = false, check, actions, footer, children }: FixLineProps) {
  return (
    <li
      data-finding-key={rowKey}
      aria-current={current || undefined}
      className={`flex scroll-mt-16 scroll-mb-32 items-start gap-1 border-t border-hairline transition-colors first:border-t-0 ${current ? CURRENT_ROW : ""}`}
    >
      <LineCheck title={title} check={check} />
      <div className="min-w-0 flex-1">
        <Disclosure
          className="border-t-0!"
          heading="h3"
          aside={<span className="max-sm:hidden">{kind}</span>}
          actions={actions}
          title={
            <span className="flex flex-col gap-0.5">
              <span className={`font-semibold ${muted ? "text-secondary" : "text-label"}`}>{title}</span>{" "}
              <span className="line-clamp-2 text-body text-secondary">
                <span className={why ? "sm:hidden" : "hidden max-sm:inline"}>{why ? `${kind} · ` : kind}</span>
                {why}
              </span>
              {marks}
            </span>
          }
        >
          {children}
        </Disclosure>
        {footer ? <div className="flex flex-col px-1 pb-2 empty:hidden">{footer}</div> : null}
      </div>
    </li>
  );
}

export function AskedWords({ text, detail = null }: { text: string; detail?: string | null }) {
  return (
    <div className="flex flex-col gap-1 rounded-control bg-muted-panel px-3.5 py-3 text-body leading-relaxed text-label-soft">
      <p className="m-0">{text}</p>
      {detail ? <p className="m-0">{detail}</p> : null}
    </div>
  );
}
