import { LevelLadder } from "@/components/shared/level-ladder/LevelLadder";
import type { Finding, VisitLadder } from "@/lib/api/types";
import { REVIEW_TEXT } from "../strings";
import { isConfirmed, visitLevel } from "../visitLevel";
import { LevelMeters } from "./LevelMeters";
import { heroStatus } from "./OverviewHero";
import { SectionLabel } from "./SectionLabel";

const WORDS = REVIEW_TEXT.hero;

export function LevelScale({ em, ladder }: { em: Finding; ladder: VisitLadder }) {
  const level = visitLevel(em);
  const status = heroStatus(em, level);
  const meters = level?.rows.filter((row) => row.element !== "time") ?? [];
  return (
    <section aria-label={WORDS.ladderLabel(ladder.family)} className="flex flex-col gap-7">
      <div className="flex flex-col gap-3.5">
        <SectionLabel as="p">{ladder.family}</SectionLabel>
        <LevelLadder
          label={WORDS.ladderLabel(ladder.family)}
          codes={ladder.levels.map((step) => step.code)}
          billed={em.code_before}
          suggested={isConfirmed(em) ? em.code_after : null}
          tone={status.tone}
          names={WORDS.roles}
        />
      </div>
      {meters.length > 0 ? <LevelMeters rows={meters} steps={ladder.mdm_steps} /> : null}
    </section>
  );
}
