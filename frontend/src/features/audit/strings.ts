import { FOLDER_TEXT } from "@/components/shared/visit-folders/strings";
import type { ProjectFolder } from "@/lib/api/types";
import { formatCount } from "@/lib/format";

function notes(count: number): string {
  return count === 1 ? "1 note" : `${formatCount(count)} notes`;
}

function folderCounts(folder: Pick<ProjectFolder, "total" | "billed_higher" | "billed_lower">): string {
  const parts = [
    notes(folder.total),
    folder.billed_higher > 0 ? `${formatCount(folder.billed_higher)} billed higher` : null,
    folder.billed_lower > 0 ? `${formatCount(folder.billed_lower)} billed lower` : null,
  ];
  return parts.filter(Boolean).join(" · ");
}

function visits(count: number): string {
  return count === 1 ? "1 visit" : `${formatCount(count)} visits`;
}

export const AUDIT_TEXT = {
  title: "Bulk audit",
  newProject: "New project",
  loading: "Loading projects",
  empty: "No projects yet",
  retry: "Try again",
  totalsLabel: "All projects",
  totals: { projects: "Projects", read: "Notes read", higher: "Billed higher", revert: "Claims to revert" },
  table: {
    label: "Projects",
    project: "Project",
    provider: "Provider",
    dates: "Dates of service",
    read: "Read",
    higher: "Billed higher",
    revert: "Claims to revert",
    status: "Status",
  },
  readOf: (read: number, total: number) => `${formatCount(read)} of ${formatCount(total)}`,
  dates: (start: string, end: string) => `${start} – ${end}`,
  states: { empty: "No notes yet", reading: "Reading", incomplete: "Not all read", ready: "Report ready", closed: "Closed" },
  project: {
    loading: "Loading project",
    everyVisit: "Every visit",
    facts: (provider: string, dates: string, codes: string) => `${provider} · ${dates} · ${codes}`,
    back: "Bulk audit",
    uploadMore: "Upload more",
    rules: "Rules",
    download: "Download report",
    close: "Close project",
    closeTitle: "Close this project?",
    closeConfirm: "Close project",
    cancel: "Cancel",
    progressLabel: "Notes read",
    progress: (read: number, total: number) => `${formatCount(read)} of ${formatCount(total)} read`,
    minutesLeft: (minutes: number) => (minutes === 1 ? "About 1 minute left" : `About ${formatCount(minutes)} minutes left`),
    hoursLeft: (hours: number) => (hours === 1 ? "About 1 hour left" : `About ${formatCount(hours)} hours left`),
    failed: (count: number) => (count === 1 ? "1 note could not be read" : `${notes(count)} could not be read`),
    failuresLabel: "Notes not read",
    outsideCodes: (count: number) => `${notes(count)} billed outside the project's codes, set aside`,
    figuresLabel: "Report",
    levelCorrect: "Level correct",
    billedHigher: "Billed higher",
    billedLower: "Billed lower",
    revert: "Claims to revert",
    audited: "Audited",
    agreement: "Coder agreement",
    notes,
    ofRead: (percent: string) => `${percent} of read`,
    medicare: "Medicare national estimate",
    unpriced: (count: number) => `Medicare national estimate · ${notes(count)} not priced`,
    compared: (count: number) => `${notes(count)} compared`,
    noCoder: "No coder levels yet",
  },
  review: {
    title: "Review",
    loading: "Loading the review",
    lanes: { approve: "Ready to confirm", coder: "Needs a coder", compliance: "Compliance" },
    audited: "Audited",
    failed: "Could not read",
    all: "All notes",
    roundLabel: (group: string) => `${group} sample`,
    round: (checked: number, samples: number, total: number) =>
      `${formatCount(checked)} of ${formatCount(samples)} sampled notes checked, of ${notes(total)} in the round`,
    passed: (count: number) => `The sample passed · ${notes(count)} to confirm`,
    waiting: (count: number, percent: number) => (percent === 0 ? "Sampling is off for this level" : `${notes(count)} waiting · ${percent}% are sampled`),
  },
  coder: {
    import: "Import coder levels",
    imported: (matched: number, rows: number, invalid: number) =>
      invalid > 0
        ? `${formatCount(matched)} of ${formatCount(rows)} rows matched · ${formatCount(invalid)} without a visit code`
        : `${formatCount(matched)} of ${formatCount(rows)} rows matched`,
  },
  flags: {
    title: "Flags",
    seenOften: "Patients seen often",
    patients: (count: number) => (count === 1 ? "1 patient" : `${formatCount(count)} patients`),
    seenOftenFacts: (threshold: number, most: number, month: string) => `${threshold} or more visits in a month · most ${most} in ${month}`,
    noneSeenOften: (threshold: number) => `None seen ${threshold} or more times in a month`,
    share: (code: string) => `${code} share`,
    shareFacts: (practice: string) => `Of this provider's visits · practice ${practice}`,
    standingFacts: (standing: string, facts: string) => `${standing} · ${facts}`,
    noShare: "No subsequent nursing facility visits read yet",
    patientRow: (patient: string, month: string) => `${patient} · ${month}`,
    visits,
    monthRow: (coded: string, total: string) => `${coded} of ${total}`,
  },
  notes: {
    title: "Notes",
    show: "Show",
    groupBy: FOLDER_TEXT.groupBy,
    kinds: FOLDER_TEXT.kinds,
    folderCounts: folderCounts,
    outcomes: { billed_higher: "Billed higher", billed_lower: "Billed lower", level_correct: "Level correct", all: "All" },
    code: "Billed code",
    anyCode: "Any",
    loading: "Loading notes",
    empty: "No notes here",
    tableLabel: "Audit notes",
    columns: {
      date: "Date of service",
      patient: "Patient",
      billed: "CPT coded",
      status: "Status",
      audited: "Audited level",
      bodha: "Bodha",
      coder: "Coder",
      revert: "To revert",
      details: "Details",
    },
    statuses: { level_correct: "Level correct", billed_higher: "Billed higher", billed_lower: "Billed lower", missing_modifier: "Missing modifier" },
    notRead: "Not read",
    unlevelled: "Visit level not confirmed",
    notYetAudited: "not yet audited",
    tables: { problems: "Table A", data: "Table B", risk: "Table C" },
    components: { present: "Required component present", absent: "Required component absent", not_required: "Not required" },
    marks: { yes: "Yes", not_mentioned: "Not mentioned" },
    comments: "Comments",
    specificComments: "Specific comments",
    detailsFor: (patient: string, day: string) => `Details for ${patient}, ${day}`,
    unnamed: "Patient not named",
    unread: "Not read yet",
    open: "Open in note review",
    decisionMaking: (level: string) => `${level} decision making`,
    minutes: (count: number) => `${formatCount(count)} minutes documented`,
    elements: {
      problems: "Number and Complexity of Problems Addressed",
      data: "Amount and/or Complexity of Data to be Reviewed and Analyzed",
      risk: "Risk of Complications and/or Morbidity or Mortality of Patient Management",
      time: "Total time on the date of service",
    },
    shown: (shown: string, needed: string) => `${shown} · needs ${needed}`,
    met: "Met",
    short: "Short",
  },
} as const;
