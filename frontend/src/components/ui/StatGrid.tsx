"use client";

import Link from "next/link";
import { createContext, useContext, type ReactNode } from "react";
import { ToneDot, type StatusTone } from "./StatusDot";

export type StatSize = "md" | "lg";

const SIZES: Record<StatSize, { grid: string; gap: string; value: string; note: string }> = {
  md: { grid: "grid-cols-[repeat(auto-fit,minmax(10rem,1fr))]", gap: "gap-1", value: "text-stat", note: "text-footnote" },
  lg: { grid: "grid-cols-[repeat(auto-fit,minmax(11rem,1fr))]", gap: "gap-1.5", value: "text-stat-lg", note: "text-subhead" },
};

export type StatColumns = 6;

const COLUMNS: Record<StatColumns, string> = {
  6: "grid-cols-2 sm:grid-cols-3 2xl:grid-cols-6",
};

const CELL = "-ml-px row-span-3 grid grid-rows-subgrid content-start border-l border-hairline px-inset py-4.5";
const LINKED = "hover:bg-row-hover focus-visible:-outline-offset-2";
const PAUSE = ",";

const StatSizeContext = createContext<StatSize>("md");

interface StatGridProps {
  label: string;
  size?: StatSize;
  columns?: StatColumns;
  children: ReactNode;
}

export function StatGrid({ label, size = "md", columns, children }: StatGridProps) {
  const grid = columns ? COLUMNS[columns] : SIZES[size].grid;
  return (
    <section aria-label={label} className={`grid ${grid} overflow-hidden rounded-panel bg-surface shadow-panel`}>
      <StatSizeContext.Provider value={size}>{children}</StatSizeContext.Provider>
    </section>
  );
}

interface StatFacts {
  label: string;
  tone?: StatusTone;
}

type StatCellProps = StatFacts &
  ({ value: ReactNode; note?: ReactNode; href?: undefined } | { value: string; note?: string; href: string | null });

function StatLabel({ label, tone }: { label: string; tone?: StatusTone }) {
  if (!tone) return <span className="text-footnote text-secondary">{label}</span>;
  return (
    <span className="flex min-w-0 items-baseline gap-1.75 text-subhead text-label-soft">
      <span className="flex h-[1lh] flex-none items-center">
        <ToneDot tone={tone} />
      </span>
      <span className="min-w-0">{label}</span>
    </span>
  );
}

function Pause() {
  return (
    <>
      <span className="sr-only">{PAUSE}</span>{" "}
    </>
  );
}

export function StatCell(props: StatCellProps) {
  const sized = SIZES[useContext(StatSizeContext)];
  const body = (
    <>
      <StatLabel label={props.label} tone={props.tone} />
      <Pause />
      <span className={`${sized.value} font-semibold tracking-title tabular-nums`}>{props.value}</span>
      {props.note ? (
        <>
          <Pause />
          <span className={`${sized.note} text-secondary`}>{props.note}</span>
        </>
      ) : null}
    </>
  );
  if (props.href == null) return <div className={`${CELL} ${sized.gap}`}>{body}</div>;
  return (
    <Link href={props.href} className={`${CELL} ${sized.gap} ${LINKED}`}>
      {body}
    </Link>
  );
}
