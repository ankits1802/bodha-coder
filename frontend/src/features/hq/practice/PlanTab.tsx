import Link from "next/link";
import type { ReactNode } from "react";
import { ChecksEditor } from "@/components/shared/practice-checks/ChecksEditor";
import { lockedChecks } from "@/components/shared/practice-checks/checkList";
import { ServiceUsageGrid } from "@/components/shared/service-tier/ServiceUsageGrid";
import { Button } from "@/components/ui/Button";
import { Panel } from "@/components/ui/Panel";
import { StatusDot } from "@/components/ui/StatusDot";
import { setPracticeChecks } from "@/lib/api/hq";
import type { HqPractice, HqPracticePage, ServiceUsage } from "@/lib/api/types";
import { FORMAT_WORDS, formatCalendarDay, formatCount } from "@/lib/format";
import { PLAN_LABELS } from "@/lib/labels";
import { organizationHref } from "../organization/organizationTabs";
import { renewalLine } from "../practiceStatus";
import { billingView } from "../practices/practiceBilling";
import { HQ_TEXT } from "../strings";

const words = HQ_TEXT.practice.plan;

function Fact({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="flex flex-col gap-1 border-b border-hairline px-4.5 py-3.5 last:border-b-0 sm:flex-row sm:gap-6">
      <dt className="text-subhead text-secondary sm:w-44 sm:flex-none">{label}</dt>
      <dd className="m-0 min-w-0">{children}</dd>
    </div>
  );
}

function Billing({ practice }: { practice: HqPractice }) {
  const view = billingView(practice);
  if (!view) return <span className="text-secondary">{words.noBilling}</span>;
  return <StatusDot tone={view.tone}>{view.label}</StatusDot>;
}

function Organization({ practice }: { practice: HqPractice }) {
  if (!practice.organization_id) return null;
  return (
    <Fact label={words.organization}>
      <span className="flex flex-col">
        <Link href={organizationHref(practice.organization_id)} className="font-medium text-label hover:underline">
          {practice.organization_name ?? practice.organization_id}
        </Link>
        <span className="text-footnote text-secondary">{practice.combined_billing ? words.combined : words.ownBilling}</span>
      </span>
    </Fact>
  );
}

function Started({ practice }: { practice: HqPractice }) {
  const day = formatCalendarDay(practice.signed_up_on, "year");
  return <>{practice.source ? words.startedOn(words.startedBy[practice.source], day) : day}</>;
}

interface PlanTabProps {
  practice: HqPractice;
  service: ServiceUsage;
  features: Pick<HqPracticePage, "checks" | "entitled_checks" | "check_tiers">;
  onChangeTier: (() => void) | null;
  onChecksSaved: () => void;
}

export function PlanTab({ practice, service, features, onChangeTier, onChecksSaved }: PlanTabProps) {
  return (
    <>
      <ServiceUsageGrid usage={service} />
      {onChangeTier ? (
        <div className="flex justify-end">
          <Button onClick={onChangeTier}>{HQ_TEXT.practice.service.change}</Button>
        </div>
      ) : null}
      {onChangeTier ? (
        <ChecksEditor
          key={JSON.stringify(features.checks)}
          checks={features.checks}
          locked={lockedChecks(features.entitled_checks, features.check_tiers)}
          save={(checks) => setPracticeChecks(practice.id, checks)}
          onSaved={onChecksSaved}
        />
      ) : null}
      <PlanFacts practice={practice} />
    </>
  );
}

function PlanFacts({ practice }: { practice: HqPractice }) {
  return (
    <Panel aria-label={words.label}>
      <dl className="m-0">
        <Fact label={words.plan}>{PLAN_LABELS[practice.plan]}</Fact>
        <Organization practice={practice} />
        <Fact label={words.renewal}>{renewalLine(practice)}</Fact>
        <Fact label={words.billing}>
          <Billing practice={practice} />
        </Fact>
        <Fact label={words.users}>
          <span className="tabular-nums">{words.usersOfSeats(formatCount(practice.users), formatCount(practice.seats))}</span>
        </Fact>
        <Fact label={words.providers}>
          <span className="tabular-nums">{formatCount(practice.providers)}</span>
        </Fact>
        <Fact label={words.admin}>
          {practice.admin_name ? (
            <span className="flex flex-col">
              <span>{practice.admin_name}</span>
              <span className="text-footnote text-secondary">{practice.admin_email ?? FORMAT_WORDS.empty}</span>
            </span>
          ) : (
            <span className="text-tertiary">{HQ_TEXT.practices.noAdmin}</span>
          )}
        </Fact>
        <Fact label={words.timeZone}>{practice.time_zone}</Fact>
        <Fact label={words.started}>
          <Started practice={practice} />
        </Fact>
      </dl>
    </Panel>
  );
}
