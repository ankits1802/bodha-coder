import type { ReactNode } from "react";
import { Disclosure } from "@/components/ui/Disclosure";
import { StatusDot, type StatusTone } from "@/components/ui/StatusDot";
import { REVIEW_TEXT } from "../strings";
import type { CountedLine, TableVerdict, WhyTable } from "../whyView";
import { StateMark } from "./CheckList";
import { QuoteList } from "./QuoteButton";

const WORDS = REVIEW_TEXT.visitWhy;
const VERDICT_TONES: Record<TableVerdict, StatusTone> = { present: "ok", absent: "bad", not_required: "neutral" };

function Verdict({ table }: { table: WhyTable }) {
  if (table.verdict) return <StatusDot tone={VERDICT_TONES[table.verdict]}>{WORDS.verdicts[table.verdict]}</StatusDot>;
  if (table.met === null) return null;
  return <StatusDot tone={table.met ? "ok" : "warn"}>{table.met ? REVIEW_TEXT.level.met : REVIEW_TEXT.level.short}</StatusDot>;
}

function Title({ table }: { table: WhyTable }) {
  return (
    <span className="flex flex-col gap-0.5">
      <span className="font-semibold">{WORDS.tables[table.element]}</span>{" "}
      <span className="flex flex-wrap items-center gap-x-2 gap-y-0.5 text-subhead text-secondary">
        <Verdict table={table} />
        {table.rule ? (
          <>
            {" "}
            <span>{table.rule}</span>
          </>
        ) : null}
      </span>
    </span>
  );
}

export function WhyPart({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="flex flex-col gap-1.5">
      <h5 className="m-0 font-sans text-caption font-semibold text-secondary">{title}</h5>
      {children}
    </div>
  );
}

function ItemLine({ item }: { item: CountedLine }) {
  return (
    <li className="flex items-start gap-2.5">
      <StateMark state={item.counted ? "pass" : "fail"} />
      <div className="flex min-w-0 flex-col gap-1">
        <span>
          <span className="font-medium">{item.label}</span>
          <span className="sr-only">{`, ${item.counted ? WORDS.counted : WORDS.uncounted}`}</span>
          {item.detail ? <span className="text-secondary"> · {item.detail}</span> : null}
        </span>
        <QuoteList quotes={item.quotes} tone={item.counted ? "ok" : "warn"} />
      </div>
    </li>
  );
}

function Checklist({ table }: { table: WhyTable }) {
  return (
    <WhyPart title={WORDS.checklist}>
      <ul className="m-0 flex list-none flex-col gap-1 p-0">
        {table.checklist.map((line) => (
          <li key={line.label} className="flex items-start justify-between gap-4 text-callout">
            <span className="flex items-start gap-2">
              <StateMark state={line.present ? "pass" : "none"} />
              <span className="pt-0.5">{line.label}</span>
            </span>{" "}
            <span className={`flex-none pt-0.5 ${line.present ? "text-ok-text" : "text-secondary"}`}>{line.present ? WORDS.checks.yes : WORDS.checks.no}</span>
          </li>
        ))}
      </ul>
    </WhyPart>
  );
}

export function WhyTableRow({ table, defaultOpen = false }: { table: WhyTable; defaultOpen?: boolean }) {
  const aside = table.level ? <span className="font-semibold text-label">{table.level}</span> : WORDS.items(table.items.length);
  const empty = table.items.length === 0 && table.dropped.length === 0 && table.checklist.length === 0;
  return (
    <Disclosure title={<Title table={table} />} aside={aside} heading="h4" defaultOpen={defaultOpen}>
      {table.items.length > 0 ? (
        <ul className="m-0 flex list-none flex-col gap-3 p-0">
          {table.items.map((item, index) => (
            <ItemLine key={`${index}-${item.label}`} item={item} />
          ))}
        </ul>
      ) : null}
      {table.dropped.length > 0 ? (
        <WhyPart title={REVIEW_TEXT.level.dropped}>
          <ul className="m-0 flex flex-col gap-0.5 pl-4.5 text-callout text-secondary">
            {table.dropped.map((line, index) => (
              <li key={`${index}-${line}`}>{line}</li>
            ))}
          </ul>
        </WhyPart>
      ) : null}
      {table.checklist.length > 0 ? <Checklist table={table} /> : null}
      {empty ? <p className="m-0 text-callout text-secondary">{WORDS.nothing}</p> : null}
    </Disclosure>
  );
}
