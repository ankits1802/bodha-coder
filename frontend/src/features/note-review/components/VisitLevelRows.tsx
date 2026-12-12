"use client";

import { StatusDot, type StatusTone } from "@/components/ui/StatusDot";
import { useOverflowing } from "@/components/ui/useOverflowing";
import { FORMAT_WORDS } from "@/lib/format";
import { REVIEW_TEXT } from "../strings";
import type { LevelComponent, LevelRow } from "../visitLevel";
import { QuoteList } from "./QuoteButton";

const WORDS = REVIEW_TEXT.level;
const HEAD = "border-b border-separator py-2 text-left text-caption font-medium whitespace-nowrap text-secondary";
const CELL = "border-b border-hairline py-2.5 align-top";

function value(figure: string | number | null): string {
  if (figure === null) return FORMAT_WORDS.empty;
  return typeof figure === "number" ? WORDS.minutes(figure) : figure;
}

const COMPONENT_TONES = { present: "ok", absent: "warn", not_required: "neutral" } as const satisfies Record<LevelComponent, StatusTone>;

function Met({ met, component }: { met: boolean | null; component: LevelComponent | null }) {
  if (component) return <StatusDot tone={COMPONENT_TONES[component]}>{WORDS.components[component]}</StatusDot>;
  if (met === null) return <>{FORMAT_WORDS.empty}</>;
  return met ? <StatusDot tone="ok">{WORDS.met}</StatusDot> : <StatusDot tone="warn">{WORDS.short}</StatusDot>;
}

export function VisitLevelRows({ rows }: { rows: LevelRow[] }) {
  const [scroller, overflowing] = useOverflowing<HTMLDivElement>();
  const scrolling = overflowing ? { role: "region", "aria-label": WORDS.tableLabel, tabIndex: 0 } : {};
  return (
    <div ref={scroller} className="overflow-x-auto" {...scrolling}>
      <table aria-label={WORDS.tableLabel} className="w-full border-collapse">
        <thead>
          <tr>
            <th scope="col" className={`${HEAD} pr-3`}>
              {WORDS.element}
            </th>
            <th scope="col" className={`${HEAD} px-3`}>
              {WORDS.needs}
            </th>
            <th scope="col" className={`${HEAD} px-3`}>
              {WORDS.shows}
            </th>
            <th scope="col" className={`${HEAD} pl-3`}>
              {WORDS.status}
            </th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.element} className="last:[&>*]:border-b-0">
              <th scope="row" className={`${CELL} pr-3 text-left font-medium`}>
                {WORDS.elements[row.element]}
              </th>
              <td className={`${CELL} px-3 tabular-nums`}>{value(row.needed)}</td>
              <td className={`${CELL} px-3`}>
                <div className="flex flex-col gap-1">
                  <span className="tabular-nums">{value(row.shown)}</span>
                  <QuoteList quotes={row.quotes} />
                </div>
              </td>
              <td className={`${CELL} pl-3`}>
                <Met met={row.met} component={row.component} />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
