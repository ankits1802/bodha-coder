"use client";

import { useId, useState, type ReactNode } from "react";
import { TextButton } from "@/components/ui/TextButton";
import type { Finding } from "@/lib/api/types";
import { findingWhy, type WhyRule } from "../findingWhy";
import { REVIEW_TEXT } from "../strings";
import { QuoteList } from "./QuoteButton";

const WORDS = REVIEW_TEXT.why;

function Part({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="flex flex-col gap-1">
      <h4 className="m-0 font-sans text-caption font-semibold text-secondary">{title}</h4>
      {children}
    </div>
  );
}

function RuleLine({ rule }: { rule: WhyRule }) {
  const where = rule.section ? WORDS.source(rule.source, rule.section) : rule.source;
  return (
    <li className="flex flex-col">
      <span className="text-footnote font-medium">{rule.title}</span>
      {rule.url ? (
        <a href={rule.url} target="_blank" rel="noreferrer" className="text-footnote text-secondary underline underline-offset-2">
          {where}
        </a>
      ) : (
        <span className="text-footnote text-secondary">{where}</span>
      )}
    </li>
  );
}

function TextList({ items }: { items: string[] }) {
  return (
    <ul className="m-0 flex flex-col gap-0.5 pl-4.5 text-footnote text-secondary">
      {items.map((item, index) => (
        <li key={`${index}-${item}`}>{item}</li>
      ))}
    </ul>
  );
}

export function WhyPanel({ finding }: { finding: Pick<Finding, "detail"> }) {
  const panelId = useId();
  const [open, setOpen] = useState(false);
  const why = findingWhy(finding);
  if (!why) return null;
  return (
    <div className="flex flex-col gap-2">
      <TextButton className="self-start text-footnote" aria-expanded={open} aria-controls={panelId} onClick={() => setOpen(!open)}>
        {WORDS.toggle}
      </TextButton>
      <div id={panelId} hidden={!open} className="rounded-field bg-muted-panel px-3.5 py-3">
        {open ? (
          <div className="flex flex-col gap-3">
            {why.rules.length > 0 ? (
              <Part title={WORDS.rules}>
                <ul className="m-0 flex list-none flex-col gap-1.5 p-0">
                  {why.rules.map((rule) => (
                    <RuleLine key={rule.id} rule={rule} />
                  ))}
                </ul>
              </Part>
            ) : null}
            {why.quotes.length > 0 ? (
              <Part title={WORDS.quotes}>
                <QuoteList quotes={why.quotes} />
              </Part>
            ) : null}
            {why.alternatives.length > 0 ? (
              <Part title={WORDS.alternatives}>
                <TextList items={why.alternatives.map((item) => (item.why ? WORDS.alternative(item.code, item.why) : item.code))} />
              </Part>
            ) : null}
            {why.wouldChange.length > 0 ? (
              <Part title={WORDS.wouldChange}>
                <TextList items={why.wouldChange} />
              </Part>
            ) : null}
          </div>
        ) : null}
      </div>
    </div>
  );
}
