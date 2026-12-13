import { ButtonLink } from "@/components/ui/ButtonLink";
import { StatusDot, type StatusTone } from "@/components/ui/StatusDot";
import type { ChecklistLine, RequiredComponent, VisitWhy, WhyLevel } from "@/lib/api/types";
import { FORMAT_WORDS } from "@/lib/format";
import { AUDIT_TEXT } from "../strings";

const words = AUDIT_TEXT.notes;
const COMPONENT_TONES: Record<RequiredComponent, StatusTone> = { present: "ok", absent: "bad", not_required: "neutral" };

function shownText(level: WhyLevel): string {
  const shown = level.shown === null ? FORMAT_WORDS.empty : String(level.shown);
  return level.met === false && level.needed !== null ? words.shown(shown, String(level.needed)) : shown;
}

function tableOf(level: WhyLevel): string | null {
  return level.element === "time" ? null : words.tables[level.element];
}

function LevelRow({ level }: { level: WhyLevel }) {
  const table = tableOf(level);
  return (
    <div className="grid gap-x-4 gap-y-0.5 border-t border-hairline py-2 first:border-t-0 sm:grid-cols-[minmax(0,1fr)_minmax(0,13rem)_minmax(0,14rem)]">
      <dt className="text-subhead">{table ? `${table} · ${words.elements[level.element]}` : words.elements[level.element]}</dt>
      <dd className="m-0 text-subhead text-secondary">{shownText(level)}</dd>
      <dd className="m-0">
        {level.component ? (
          <StatusDot tone={COMPONENT_TONES[level.component]}>{words.components[level.component]}</StatusDot>
        ) : level.met === null ? null : (
          <StatusDot tone={level.met ? "ok" : "bad"}>{level.met ? words.met : words.short}</StatusDot>
        )}
      </dd>
    </div>
  );
}

function Checklist({ lines }: { lines: ChecklistLine[] }) {
  return (
    <div className="flex flex-col gap-1">
      <span className="text-subhead font-semibold">{words.specificComments}</span>
      <ul aria-label={words.specificComments} className="m-0 grid list-none gap-x-6 gap-y-1 p-0 sm:grid-cols-2">
        {lines.map((line) => (
          <li key={`${line.table}:${line.item}`} className="flex items-baseline justify-between gap-3 text-subhead">
            <span className="min-w-0">{line.item}</span>
            <span className={`flex-none ${line.mark === "yes" ? "" : "text-secondary"}`}>{words.marks[line.mark]}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}

export function WhyBreakdown({ href, why }: { href: string; why: VisitWhy | null }) {
  return (
    <div className="flex flex-col gap-3 py-1">
      {why?.mdm_level ? <span className="text-subhead font-semibold">{words.decisionMaking(why.mdm_level)}</span> : null}
      {why?.time_minutes ? <span className="text-subhead text-secondary">{words.minutes(why.time_minutes)}</span> : null}
      {why && why.levels.length > 0 ? (
        <dl className="m-0 flex flex-col">
          {why.levels.map((level) => (
            <LevelRow key={level.element} level={level} />
          ))}
        </dl>
      ) : null}
      {why?.reasoning ? <p className="m-0 max-w-[70ch] text-body">{why.reasoning}</p> : null}
      {why?.recommendation ? (
        <div className="flex flex-col gap-1">
          <span className="text-subhead font-semibold">{words.comments}</span>
          <p className="m-0 max-w-[70ch] text-body">{why.recommendation}</p>
        </div>
      ) : null}
      {why && why.checklist.length > 0 ? <Checklist lines={why.checklist} /> : null}
      {why ? null : <span className="text-subhead text-secondary">{words.unread}</span>}
      <span>
        <ButtonLink href={href} size="sm">
          {words.open}
        </ButtonLink>
      </span>
    </div>
  );
}
