import { monthLabel } from "@/components/shared/month-picker/months";
import { MonthShares, STANDING_TONES, SeenOftenList } from "@/components/shared/visit-patterns/VisitPatterns";
import { VISIT_PATTERN_TEXT } from "@/components/shared/visit-patterns/strings";
import { SectionHeader } from "@/components/ui/SectionHeader";
import type { ProjectFlags as Flags, ProjectShare } from "@/lib/api/types";
import { formatPercent } from "@/lib/format";
import { AUDIT_TEXT } from "../strings";
import { patientCount } from "../auditFacts";
import { FlagCard } from "./FlagCard";

const words = AUDIT_TEXT.flags;

function SeenOftenFlag({ flags }: { flags: Flags }) {
  const [most] = flags.seen_often;
  const facts = most ? words.seenOftenFacts(flags.threshold, most.visits, monthLabel(most.month)) : words.noneSeenOften(flags.threshold);
  return (
    <FlagCard title={words.seenOften} tone={most ? "warn" : "ok"} value={words.patients(patientCount(flags.seen_often))} facts={facts}>
      {most ? <SeenOftenList patients={flags.seen_often} withProvider={false} heading="h4" /> : null}
    </FlagCard>
  );
}

function ShareFlag({ share }: { share: ProjectShare }) {
  const compared = share.project.visits > 0 ? words.shareFacts(formatPercent(share.practice.share)) : words.noShare;
  const facts = words.standingFacts(VISIT_PATTERN_TEXT.standing[share.standing], compared);
  return (
    <FlagCard title={words.share(share.code)} tone={STANDING_TONES[share.standing]} value={formatPercent(share.project.share)} facts={facts}>
      {share.months.length > 0 ? <MonthShares months={share.months} /> : null}
    </FlagCard>
  );
}

export function ProjectFlags({ flags }: { flags: Flags }) {
  return (
    <section aria-labelledby="audit-flags" className="flex flex-col gap-2.5">
      <SectionHeader id="audit-flags" title={words.title} />
      <div className="grid grid-cols-[repeat(auto-fit,minmax(18rem,1fr))] items-start gap-3.5">
        <SeenOftenFlag flags={flags} />
        {flags.share ? <ShareFlag share={flags.share} /> : null}
      </div>
    </section>
  );
}
