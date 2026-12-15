import { monthLabel } from "@/components/shared/month-picker/months";
import { MonthShares, STANDING_TONES, SeenOftenList } from "@/components/shared/visit-patterns/VisitPatterns";
import { VISIT_PATTERN_TEXT } from "@/components/shared/visit-patterns/strings";
import { SectionHeader } from "@/components/ui/SectionHeader";
import type { StatusTone } from "@/components/ui/StatusDot";
import { RULE_TEXT } from "@/components/shared/project-rules/strings";
import { ruleChips, ruleTitle } from "@/components/shared/project-rules/ruleWords";
import type { ProjectFlags as Flags, ProjectRule, ProjectShare } from "@/lib/api/types";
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

function ruleTone(rule: ProjectRule): StatusTone {
  if (rule.hits > 0) return "warn";
  return rule.unchecked > 0 ? "neutral" : "ok";
}

function RuleFlag({ rule, others }: { rule: ProjectRule; others: readonly ProjectRule[] }) {
  const unchecked = rule.unchecked > 0 ? [RULE_TEXT.unchecked(rule.unchecked)] : [];
  const facts = [...ruleChips(rule, others), ...unchecked].join(" · ");
  return <FlagCard title={ruleTitle(rule)} tone={ruleTone(rule)} value={RULE_TEXT.hits(rule.hits)} facts={facts}>{null}</FlagCard>;
}

export function ProjectFlags({ flags, rules = [] }: { flags: Flags; rules?: readonly ProjectRule[] }) {
  return (
    <section aria-labelledby="audit-flags" className="flex flex-col gap-2.5">
      <SectionHeader id="audit-flags" title={words.title} />
      <div className="grid grid-cols-[repeat(auto-fit,minmax(18rem,1fr))] items-start gap-3.5">
        <SeenOftenFlag flags={flags} />
        {flags.share ? <ShareFlag share={flags.share} /> : null}
        {rules
          .filter((rule) => rule.status === "approved")
          .map((rule) => (
            <RuleFlag key={rule.id} rule={rule} others={rules} />
          ))}
      </div>
    </section>
  );
}
