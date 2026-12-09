"use client";

import { useId, useState } from "react";
import { Chevron } from "@/components/ui/Chevron";
import type { NoteDetail } from "@/lib/api/types";
import { useSession } from "@/lib/session/useSession";
import type { ReviewPermissions } from "../permissions";
import { providerStepLine } from "../providerStep";
import { REVIEW_TEXT } from "../strings";
import { ClaimActions, type ClaimActionsProps } from "./ClaimActions";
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
      className="mr-auto inline-flex h-8 cursor-pointer items-center gap-1 rounded-full border-0 bg-transparent px-1.5 text-subhead font-medium text-label hover:bg-fill-plain-hover sm:hidden"
    >
      <span className="max-[380px]:sr-only">{REVIEW_TEXT.claim}</span>
      <Chevron direction="down" className={`flex-none text-tertiary transition-transform duration-200 motion-reduce:transition-none ${open ? "" : "rotate-180"}`} />
    </button>
  );
}

export function ClaimBar(props: ClaimActionsProps) {
  const { detail, permissions, actions } = props;
  const [open, setOpen] = useState(false);
  const detailsId = useId();
  return (
    <div data-usage-step="claim" className="sticky bottom-0 z-10 flex-none border-t border-separator bg-surface/95 backdrop-blur-xl">
      <div className="flex flex-wrap items-center justify-between gap-x-3.5 gap-y-2.5 px-4 py-2.5 sm:gap-y-3.5 sm:px-8 sm:py-3">
        <div id={detailsId} className={`min-w-0 flex-col gap-1 max-sm:w-full sm:flex ${open ? "flex" : "hidden"}`}>
          <ClaimDetails detail={detail} permissions={permissions} />
        </div>
        <div className="flex w-full flex-wrap items-center justify-end gap-1.5 sm:w-auto sm:justify-start sm:gap-2">
          <ClaimToggle open={open} controls={detailsId} onToggle={() => setOpen(!open)} />
          {actions.error ? (
            <span role="alert" className="text-footnote text-bad-text max-sm:order-first max-sm:basis-full">
              {actions.error}
            </span>
          ) : null}
          <ClaimActions {...props} />
        </div>
      </div>
    </div>
  );
}
