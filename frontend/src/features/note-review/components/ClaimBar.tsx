"use client";

import { useId, useState } from "react";
import { FoldChevron } from "@/components/ui/Chevron";
import type { NoteDetail } from "@/lib/api/types";
import { useSession } from "@/lib/session/useSession";
import type { ReviewPermissions } from "../permissions";
import { providerStepLine } from "../providerStep";
import { REVIEW_TEXT } from "../strings";
import { ClaimMainActions, ClaimMinorActions, type ClaimActionsProps } from "./ClaimActions";
import { EstimateSummary } from "./ClaimEstimate";
import { LinkedClaimCodes } from "./LinkedClaimCodes";

function ClaimDetails({ detail, permissions }: { detail: NoteDetail; permissions: ReviewPermissions }) {
  const { user } = useSession();
  const step = permissions.approve ? providerStepLine(detail, user?.practice ?? null) : null;
  return (
    <>
      <div className="flex min-w-0 flex-wrap items-center gap-1.5">
        <span className="mr-1 text-subhead text-secondary">{REVIEW_TEXT.claim}</span>
        {detail.claim.length > 0 ? (
          <LinkedClaimCodes noteId={detail.note.id} claim={detail.claim} estimate={detail.estimate} editable={permissions.decide} />
        ) : (
          <span className="text-subhead text-tertiary">{REVIEW_TEXT.claimEmpty}</span>
        )}
      </div>
      {detail.estimate ? <EstimateSummary estimate={detail.estimate} /> : null}
      {step ? <span className="text-footnote text-secondary">{step}</span> : null}
    </>
  );
}

function ClaimToggle({ open, controls, onToggle }: { open: boolean; controls: string; onToggle: () => void }) {
  return (
    <button
      type="button"
      aria-expanded={open}
      aria-controls={controls}
      onClick={onToggle}
      className="mr-auto inline-flex h-8 cursor-pointer items-center gap-1.5 rounded-full border-0 bg-transparent px-2 text-subhead font-medium text-label hover:bg-fill-plain-hover pointer-coarse:min-h-11 sm:hidden short:mr-0 short:inline-flex!"
    >
      {REVIEW_TEXT.claim}
      <FoldChevron open={!open} />
    </button>
  );
}

export function ClaimBar(props: ClaimActionsProps) {
  const { detail, permissions, actions } = props;
  const [open, setOpen] = useState(false);
  const detailsId = useId();
  return (
    <div data-usage-step="claim" className="sticky bottom-0 z-10 flex-none border-t border-separator bg-surface/95 pb-home backdrop-blur-xl">
      <div className="flex flex-col gap-2.5 px-4 py-2.5 sm:flex-row sm:flex-wrap sm:items-center sm:justify-between sm:gap-x-3.5 sm:gap-y-3.5 sm:px-8 sm:py-3 short:px-4 short:py-1">
        <div id={detailsId} className={`min-w-0 flex-col gap-1 sm:flex ${open ? "flex" : "hidden short:hidden!"}`}>
          <ClaimDetails detail={detail} permissions={permissions} />
        </div>
        <div className="flex flex-col gap-2 sm:flex-row sm:flex-wrap sm:items-center short:flex-1 short:flex-nowrap">
          {actions.error ? (
            <span role="alert" className="text-footnote text-bad-text">
              {actions.error}
            </span>
          ) : null}
          <div className="flex items-center gap-1.5 sm:contents">
            <ClaimToggle open={open} controls={detailsId} onToggle={() => setOpen(!open)} />
            <ClaimMinorActions {...props} />
          </div>
          <div className="grid auto-cols-fr grid-flow-col gap-2 empty:hidden sm:flex sm:items-center short:ml-auto">
            <ClaimMainActions {...props} />
          </div>
        </div>
      </div>
    </div>
  );
}
