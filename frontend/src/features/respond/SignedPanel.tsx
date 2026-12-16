import type { ReactNode } from "react";
import { CheckMark } from "@/components/ui/CheckMark";
import { Panel } from "@/components/ui/Panel";
import { formatCalendarDay, formatDateTime } from "@/lib/format";
import { RESPOND_TEXT } from "./strings";

interface SignedPanelProps {
  title: string;
  addendumText: string;
  serviceDate: string;
  answeredAt: string | null;
  action?: ReactNode;
}

export function SignedPanel({ title, addendumText, serviceDate, answeredAt, action }: SignedPanelProps) {
  return (
    <Panel role="status" inset="statement" className="flex flex-col items-center gap-2.5 text-center">
      <span aria-hidden="true" className="flex size-14 items-center justify-center rounded-full bg-ok text-white">
        <CheckMark size={26} />
      </span>
      <h2 className="mt-1.5 mb-0 font-sans text-title3 font-semibold tracking-headline">{title}</h2>
      <p className="m-0 text-secondary">{addendumText ? RESPOND_TEXT.signedFor(formatCalendarDay(serviceDate, "long")) : RESPOND_TEXT.nothingAdded}</p>
      {answeredAt ? <p className="m-0 text-subhead text-secondary">{RESPOND_TEXT.signedAt(formatDateTime(answeredAt))}</p> : null}
      {addendumText ? (
        <div className="mt-2 w-full rounded-field bg-chip px-4 py-3.5 text-left">
          <h3 className="m-0 mb-1 font-sans text-caption font-semibold text-tertiary">{RESPOND_TEXT.addendum}</h3>
          <p className="m-0 text-body-lg whitespace-pre-wrap">{addendumText}</p>
        </div>
      ) : null}
      {action ? <div className="mt-3">{action}</div> : null}
    </Panel>
  );
}
