import { formatCount } from "@/lib/format";
import type { ExamSystem, RequiredElementKey, UnmappedPart } from "@/lib/api/types";

function notes(count: number): string {
  return count === 1 ? "1 note" : `${formatCount(count)} notes`;
}

const SYSTEMS: Record<ExamSystem, string> = {
  constitutional: "Constitutional",
  eyes: "Eyes",
  ent: "Ears, nose and throat",
  neck: "Neck",
  cardiovascular: "Cardiovascular",
  respiratory: "Respiratory",
  gastrointestinal: "Gastrointestinal",
  genitourinary: "Genitourinary",
  musculoskeletal: "Musculoskeletal",
  skin: "Skin",
  neurological: "Neurological",
  psychiatric: "Psychiatric",
  "hematologic/lymphatic": "Hematologic and lymphatic",
  endocrine: "Endocrine",
  "allergic/immunologic": "Allergic and immunologic",
};

const ELEMENTS: Record<RequiredElementKey, string> = {
  chief_complaint: "Chief complaint",
  history_of_present_illness: "History of present illness",
  interval_history: "Interval history",
  review_of_systems: "Review of systems",
  vital_signs: "Vital signs",
  physical_examination: "Physical examination",
  assessment: "Assessment",
  plan: "Plan",
  medications: "Medications",
  allergies: "Allergies",
  follow_up: "Follow-up",
  signature: "Signature",
};

const REASONS: Record<UnmappedPart["reason"], string> = {
  not_recorded: "A note doesn't record it in a way Bodha can check",
  outside_records: "It needs records outside the note",
  no_check: "Bodha has no check for this yet",
  incomplete: "Bodha could not turn all of it into rules, so it proposed none of them; say it again more plainly",
  not_sent: "Not sent: Bodha reads 20 sentences at a time; send it again",
};

const DICTATION_PROBLEMS = {
  blocked: "Bodha can't use the microphone. Allow it for this site and try again.",
  silent: "No speech was heard. Try again.",
  no_microphone: "No microphone was found.",
  stopped: "Dictation stopped. Try again.",
} as const;

export const RULE_TEXT = {
  title: "Rules",
  needsProject: "Fill in the name and dates above to add rules",
  back: "Bulk audit",
  loading: "Loading rules",
  retry: "Try again",
  ask: "What should Bodha look for?",
  dictate: "Dictate",
  stopDictating: "Stop dictating",
  turn: "Turn into rules",
  listTitle: "This audit's rules",
  empty: "No rules yet",
  summary: (approved: number, proposed: number) =>
    [approved > 0 ? `${formatCount(approved)} approved` : null, proposed > 0 ? `${formatCount(proposed)} to approve` : null].filter(Boolean).join(" · "),
  approved: "Approved",
  approve: "Approve",
  partOf: "Part of a combined rule",
  unchecked: (count: number) => `Not checked on ${notes(count)}`,
  tooLong: (limit: number) => `At most ${formatCount(limit)} characters; shorten it to turn it into rules`,
  dictation: DICTATION_PROBLEMS,
  rulesFailed: "Rules could not load",
  edit: "Edit",
  remove: "Remove",
  save: "Save",
  cancel: "Cancel",
  hits: notes,
  systems: SYSTEMS,
  elements: ELEMENTS,
  reasons: REASONS,
  unmapped: (text: string, reason: string) => `${text} · ${reason}`,
  kinds: {
    ros_minimal: "Review of systems names one system or none",
    exam_systems_below: (count: number) => `Exam covers fewer than ${formatCount(count)} organ systems`,
    exam_vitals_only: (systems: string) => `${systems} exam is vital signs only`,
    billed_code_in: (codes: string) => `Billed ${codes}`,
    required_element_absent: (element: string) => `${element} is missing`,
    all_of: (count: number) => `All of ${formatCount(count)} rules`,
  },
  chips: {
    ros: "Review of systems",
    rosShort: "≤ 1 system",
    exam: "Physical examination",
    below: (count: number) => `Systems < ${formatCount(count)}`,
    vitalsOnly: (system: string) => `${system} = vital signs only`,
    billed: (codes: string) => `Billed codes: ${codes}`,
    element: "Required element",
    absent: (element: string) => `${element} absent`,
  },
  fields: {
    count: "Fewer than",
    systems: "Exam systems",
    codes: "Billed codes",
    element: "Required element",
  },
  newProjectRow: "Rules",
  approvedCount: (count: number) => `${formatCount(count)} approved`,
  rulesFor: (name: string) => `Rules for ${name}`,
  close: "Close",
  flagTitle: "Rules",
  flagValue: notes,
  flagFacts: (count: number) => (count === 1 ? "1 approved rule" : `${formatCount(count)} approved rules`),
  showNotes: (title: string, count: string) => `${title}, ${count}`,
  ruleFilter: "Rule",
  anyRule: "Any",
  practice: {
    title: "Practice rules",
    add: "Add practice rules",
    updating: "Updating rule results",
  },
} as const;
