"use client";

import { Fragment, useId } from "react";
import { Button } from "@/components/ui/Button";
import { useCopy } from "@/hooks/useCopy";
import { planParts } from "../refinedPlan";
import { REVIEW_TEXT } from "../strings";
import { SubHeading } from "./MajorHeading";

const words = REVIEW_TEXT.refined;

export function RefinedPlan({ text }: { text: string }) {
  const copier = useCopy();
  const headingId = useId();
  return (
    <div role="group" aria-labelledby={headingId} className="flex flex-col gap-2.5">
      <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-0.5">
        <SubHeading id={headingId} as="h4">
          {words.title}
        </SubHeading>
        <span className="text-subhead text-secondary">{words.source}</span>
      </div>
      <p className="m-0 rounded-field border border-dashed border-separator bg-page px-3.5 py-3 whitespace-pre-wrap break-words">
        {planParts(text).map((part, index) =>
          part.placeholder ? (
            <mark key={index} className="text-label hl-warn">
              <span className="sr-only">{`${words.missing} `}</span>
              {part.text}
              <span className="sr-only">{` ${words.missingEnd}`}</span>
            </mark>
          ) : (
            <Fragment key={index}>{part.text}</Fragment>
          ),
        )}
      </p>
      <span className="flex flex-wrap items-center gap-3">
        <Button size="sm" aria-label={words.copyLabel} onClick={() => void copier.copy(text)}>
          {words.copy}
        </Button>
        {copier.state !== "idle" ? (
          <span role="status" className="text-footnote text-secondary">
            {copier.state === "copied" ? words.copied : words.copyFailed}
          </span>
        ) : null}
      </span>
    </div>
  );
}
