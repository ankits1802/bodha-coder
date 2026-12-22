import { Button } from "@/components/ui/Button";
import type { BilledSource, Finding, NoteDetail } from "@/lib/api/types";
import { formatMoneyChange } from "@/lib/format";
import { missingVisitCode, sourceCaption, type MissingVisitCode } from "../billedCode";
import { REVIEW_TEXT } from "../strings";
import { isConfirmed, visitLevel } from "../visitLevel";
import { SectionLabel } from "./SectionLabel";

const WORDS = REVIEW_TEXT.fix.code;
const HERO = REVIEW_TEXT.hero;
const CODE = "m-0 font-display text-stat leading-none font-bold tracking-headline tabular-nums";

function CodeColumn({ label, code, caption, tone }: { label: string; code: string; caption: string | null; tone: string }) {
  return (
    <div className="flex flex-col gap-1">
      <SectionLabel as="p">{label}</SectionLabel>
      <p className={`${CODE} ${tone}`}>{code}</p>
      {caption ? <p className="m-0 text-footnote text-secondary tabular-nums">{caption}</p> : null}
    </div>
  );
}

function MissingCode({ missing, onAdd }: { missing: MissingVisitCode; onAdd: (() => void) | null }) {
  return (
    <div className="flex min-w-0 flex-col items-start gap-2 rounded-panel bg-warn-surface px-4.5 py-3.5">
      <p className="m-0 text-caption font-semibold tracking-[0.06em] text-warn-text uppercase">{HERO.codedBy}</p>
      <p className="m-0 font-semibold text-label">{WORDS[missing]}</p>
      {onAdd ? (
        <Button size="sm" onClick={onAdd}>
          {WORDS.add}
        </Button>
      ) : null}
    </div>
  );
}

function billedHigher(em: Finding): boolean {
  const verdict = visitLevel(em)?.verdict;
  return verdict ? verdict === "upcoded" : em.action === "lower";
}

function CodeCard({ em, source }: { em: Finding & { code_before: string }; source: BilledSource | null }) {
  const higher = billedHigher(em);
  const suggested = isConfirmed(em) ? em.code_after : null;
  const difference = em.amount_change ? REVIEW_TEXT.amountChange(formatMoneyChange(em.amount_change)) : null;
  return (
    <div role="group" aria-label={WORDS.label} className="flex w-fit max-w-full flex-wrap items-start gap-x-5.5 gap-y-3 rounded-panel bg-muted-panel px-4.5 py-3.5">
      <CodeColumn label={HERO.codedBy} code={em.code_before} caption={sourceCaption(source)} tone={higher ? "text-bad-text" : "text-label"} />
      {suggested ? <CodeColumn label={HERO.roles.suggested} code={suggested} caption={difference} tone="text-label" /> : null}
    </div>
  );
}

function hasBilledCode(em: Finding | undefined): em is Finding & { code_before: string } {
  return em !== undefined && em.code_before !== null;
}

function differs(em: Finding): boolean {
  return isConfirmed(em) && em.code_after !== null && em.code_after !== em.code_before;
}

type CardDetail = Pick<NoteDetail, "note" | "findings" | "analysis" | "history">;

export function ProviderCodeCard({ detail, onAdd }: { detail: CardDetail; onAdd: (() => void) | null }) {
  const source = detail.note.billed_source ?? null;
  const missing = missingVisitCode(detail);
  if (missing) return <MissingCode missing={missing} onAdd={onAdd} />;
  const em = detail.findings.find((finding) => finding.kind === "em");
  return hasBilledCode(em) && differs(em) ? <CodeCard em={em} source={source} /> : null;
}
