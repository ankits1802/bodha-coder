import { ButtonLink } from "@/components/ui/ButtonLink";
import { StatusDot } from "@/components/ui/StatusDot";
import type { VisitWhy, WhyLevel } from "@/lib/api/types";
import { FORMAT_WORDS } from "@/lib/format";
import { notePath } from "@/lib/paths";
import { AUDIT_TEXT } from "../strings";

const words = AUDIT_TEXT.notes;

function shownText(level: WhyLevel): string {
  const shown = level.shown === null ? FORMAT_WORDS.empty : String(level.shown);
  return level.met === false && level.needed !== null ? words.shown(shown, String(level.needed)) : shown;
}

function LevelRow({ level }: { level: WhyLevel }) {
  return (
    <div className="grid gap-x-4 gap-y-0.5 border-t border-hairline py-2 first:border-t-0 sm:grid-cols-[minmax(0,1fr)_minmax(0,13rem)_5rem]">
      <dt className="text-subhead">{words.elements[level.element]}</dt>
      <dd className="m-0 text-subhead text-secondary">{shownText(level)}</dd>
      <dd className="m-0">
        {level.met === null ? null : <StatusDot tone={level.met ? "ok" : "bad"}>{level.met ? words.met : words.short}</StatusDot>}
      </dd>
    </div>
  );
}

export function WhyBreakdown({ noteId, why }: { noteId: string; why: VisitWhy | null }) {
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
      {why ? null : <span className="text-subhead text-secondary">{words.unread}</span>}
      <span>
        <ButtonLink href={notePath(noteId)} size="sm">
          {words.open}
        </ButtonLink>
      </span>
    </div>
  );
}
