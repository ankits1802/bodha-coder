import { Panel } from "@/components/ui/Panel";
import { StatusDot } from "@/components/ui/StatusDot";
import type { ProviderLevelRow } from "@/lib/api/types";
import { RESPOND_TEXT } from "./strings";

const WORDS = RESPOND_TEXT.levelRows;

export function figureWords(figure: string | number | null): string {
  if (figure === null) return WORDS.nothing;
  return typeof figure === "number" ? WORDS.minutes(figure) : figure;
}

export function rowLine(row: ProviderLevelRow): string {
  const shows = WORDS.shows(figureWords(row.shown));
  return row.needed === null ? shows : `${WORDS.needs(figureWords(row.needed))} · ${shows}`;
}

function Met({ met }: { met: boolean | null }) {
  if (met === null) return null;
  return met ? <StatusDot tone="ok">{WORDS.met}</StatusDot> : <StatusDot tone="warn">{WORDS.short}</StatusDot>;
}

export function LevelRows({ rows }: { rows: ProviderLevelRow[] }) {
  return (
    <Panel aria-label={WORDS.label} className="px-inset py-2">
      <ul className="m-0 flex list-none flex-col p-0">
        {rows.map((row) => (
          <li key={row.element} className="flex flex-col gap-1 border-t border-hairline py-3 first:border-t-0">
            <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
              <h3 className="m-0 font-sans text-body-lg font-semibold">{WORDS.elements[row.element]}</h3>
              <Met met={row.met} />
            </div>
            <p className="m-0 text-subhead text-secondary tabular-nums">
              {rowLine(row)}
            </p>
            {row.quotes.map((quote) => (
              <p key={quote} className="m-0 text-subhead text-secondary">
                {RESPOND_TEXT.quoted(quote)}
              </p>
            ))}
          </li>
        ))}
      </ul>
    </Panel>
  );
}
