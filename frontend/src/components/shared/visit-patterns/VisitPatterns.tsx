import Link from "next/link";
import { monthLabel } from "@/components/shared/month-picker/months";
import { Disclosure } from "@/components/ui/Disclosure";
import type { StatusTone } from "@/components/ui/StatusDot";
import type { MonthShare, PatientSeenOften, ShareStanding } from "@/lib/api/types";
import { formatCalendarDay, formatPercent } from "@/lib/format";
import { notePath } from "@/lib/paths";
import { VISIT_PATTERN_TEXT } from "./strings";

const words = VISIT_PATTERN_TEXT;

export const STANDING_TONES: Record<ShareStanding, StatusTone> = { far_above: "bad", above: "warn", in_range: "ok", few: "neutral", no_baseline: "neutral" };

function patientKey(patient: PatientSeenOften): string {
  return `${patient.provider_id}:${patient.month}:${patient.notes[0]?.id ?? patient.patient_name}`;
}

function PatientSummary({ patient, withProvider }: { patient: PatientSeenOften; withProvider: boolean }) {
  const month = monthLabel(patient.month);
  return (
    <span className="grid grid-cols-[minmax(0,1.4fr)_minmax(0,1fr)] items-baseline gap-4">
      <span className="truncate font-medium">{patient.patient_name}</span>{" "}
      <span className="truncate text-subhead text-secondary">{withProvider ? words.facts(patient.provider_name, month) : month}</span>
    </span>
  );
}

interface SeenOftenListProps {
  patients: PatientSeenOften[];
  withProvider: boolean;
  heading: "h3" | "h4";
}

export function SeenOftenList({ patients, withProvider, heading }: SeenOftenListProps) {
  return (
    <div role="group" aria-label={words.patientsLabel} className="flex flex-col">
      {patients.map((patient) => (
        <Disclosure
          key={patientKey(patient)}
          size="sm"
          heading={heading}
          title={<PatientSummary patient={patient} withProvider={withProvider} />}
          aside={words.visits(patient.visits)}
        >
          <ul className="m-0 flex list-none flex-wrap gap-x-4 gap-y-1.5 p-0">
            {patient.notes.map((note) => (
              <li key={note.id}>
                <Link href={notePath(note.id)} className="text-subhead tabular-nums hover:underline">
                  {formatCalendarDay(note.service_date, "year")}
                </Link>
              </li>
            ))}
          </ul>
        </Disclosure>
      ))}
    </div>
  );
}

export function MonthShares({ months }: { months: MonthShare[] }) {
  return (
    <ul aria-label={words.monthsLabel} className="m-0 flex list-none flex-col p-0">
      {months.map((month) => (
        <li key={month.month} className="grid grid-cols-[minmax(0,1fr)_auto_4rem] items-baseline gap-4 border-t border-hairline py-2 text-subhead first:border-t-0">
          <span>{monthLabel(month.month)}</span>
          <span className="text-secondary tabular-nums">{words.coded(month.coded, month.visits)}</span>
          <span className="text-right font-semibold tabular-nums">{formatPercent(month.share)}</span>
        </li>
      ))}
    </ul>
  );
}
