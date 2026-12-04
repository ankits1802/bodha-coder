import { StatusDot } from "@/components/ui/StatusDot";
import type { Finding } from "@/lib/api/types";
import { REVIEW_TEXT } from "../strings";
import { VERDICT_TONES, type VisitLevel } from "../visitLevel";
import { VisitLevelNotes } from "./VisitLevelNotes";
import { VisitLevelRows } from "./VisitLevelRows";

const WORDS = REVIEW_TEXT.level;

interface VisitLevelCardProps {
  level: VisitLevel;
  em: Pick<Finding, "code_before" | "code_after" | "reasoning">;
}

export function VisitLevelCard({ level, em }: VisitLevelCardProps) {
  return (
    <section aria-label={WORDS.title} className="flex flex-col gap-3 border-t border-hairline pt-4">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
        <h3 className="m-0 font-sans text-body-lg font-semibold">{WORDS.title}</h3>
        {level.verdict ? <StatusDot tone={VERDICT_TONES[level.verdict]}>{WORDS.verdicts[level.verdict]}</StatusDot> : null}
      </div>
      <VisitLevelRows rows={level.rows} />
      <VisitLevelNotes level={level} em={em} />
    </section>
  );
}
