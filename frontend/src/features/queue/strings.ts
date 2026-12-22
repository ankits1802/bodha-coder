import { FOLDER_TEXT } from "@/components/shared/visit-folders/strings";
import type { BuiltinViewKey, GroupRound, QueueBatch, QueueSort, RoundApproved } from "@/lib/api/types";
import { formatCount } from "@/lib/format";
import type { QueueGrouping } from "./useQueueFilters";

function notes(count: number): string {
  return count === 1 ? "1 note" : `${formatCount(count)} notes`;
}

function batchCounts(batch: Pick<QueueBatch, "total" | "ready" | "reading" | "failed">): string {
  const parts = [
    notes(batch.total),
    batch.ready > 0 ? `${formatCount(batch.ready)} ready` : null,
    batch.reading > 0 ? `${formatCount(batch.reading)} reading` : null,
    batch.failed > 0 ? `${formatCount(batch.failed)} couldn't read` : null,
  ];
  return parts.filter(Boolean).join(" · ");
}

export const QUEUE_TEXT = {
  title: "Review Queue",
  subtitle: {
    month: (total: number, months: number) => (months > 1 ? `${notes(total)} in ${formatCount(months)} months` : notes(total)),
    week: (total: number, weeks: number) => (weeks > 1 ? `${notes(total)} in ${formatCount(weeks)} weeks` : notes(total)),
    upload: (total: number, batches: number) => (batches > 1 ? `${notes(total)} in ${formatCount(batches)} batches` : notes(total)),
  } satisfies Record<QueueGrouping, (total: number, sections: number) => string>,
  reviewNext: "Review next",
  groupBy: FOLDER_TEXT.groupBy,
  groupings: { month: FOLDER_TEXT.kinds.month, week: FOLDER_TEXT.kinds.week, upload: "Upload" } satisfies Record<QueueGrouping, string>,
  sections: {
    review: {
      month: { text: "Review this month", label: (name: string) => `Review this month, ${name}` },
      week: { text: "Review this week", label: (name: string) => `Review this week, ${name}` },
      upload: { text: "Review this batch", label: (name: string) => `Review this batch, ${name}` },
    } satisfies Record<QueueGrouping, { text: string; label: (name: string) => string }>,
  },
  batches: {
    filter: "Batch",
    every: "Every batch",
    missing: "That batch has no notes in this view",
    counts: batchCounts,
    actions: (name: string) => `Batch actions for ${name}`,
    rename: "Rename batch",
    voidAll: (count: number) => (count === 1 ? "Void 1 note…" : `Void all ${notes(count)}…`),
    renameTitle: "Rename Batch",
    name: "Name",
    save: "Save",
    nameEmpty: "Give the batch a name",
    voidTitle: (name: string) => `Void ${name}?`,
    voidFacts: (count: number, day: string, by: string | null) =>
      by ? `${notes(count)} · uploaded ${day} by ${by}` : `${notes(count)} · uploaded ${day}`,
    loading: "Loading the batch",
  },
  couldNotRead: (reason: string | null) => (reason ? `Couldn't read · ${reason}` : "Couldn't read"),
  readOneAgain: "Read again",
  readOneAgainLabel: (name: string) => `Read again, ${name}`,
  readAgain: (count: string) => `Read ${count} again`,
  readingAgain: (count: string) => `${count} sent to be read again`,
  filters: {
    title: "Filters",
    button: (on: number) => (on > 0 ? `Filters (${formatCount(on)})` : "Filters"),
    clear: "Clear filters",
    done: "Done",
  },
  laneFilter: "Show notes",
  all: "All",
  search: "Search",
  provider: "Provider",
  allProviders: "All providers",
  groupFilter: "Visit level",
  allGroups: "Every level",
  groupOption: (group: string, count: string) => `${group} (${count})`,
  round: {
    label: (group: string) => `${group} sample`,
    loading: "Loading the sample",
    retry: "Try again",
    unnamed: "Patient not read",
    sampleLine: (provider: string, day: string) => `${provider} · ${day}`,
    waiting: "Not checked",
    draw: "Draw a sample",
    approve: (next: number, total: number) => (next < total ? `Approve next ${formatCount(next)} of ${formatCount(total)}` : `Approve ${notes(total)}`),
    confirm: (next: number, total: number) => (next < total ? `Confirm next ${formatCount(next)} of ${formatCount(total)}` : `Confirm ${notes(total)}`),
    ended: "The sample missed; these notes go back for one-by-one review",
    approved: (done: RoundApproved): string => {
      const approved = done.approved.length === 1 ? "1 note approved" : `${formatCount(done.approved.length)} notes approved`;
      const skipped = done.skipped.length === 0 ? "" : ` · ${formatCount(done.skipped.length)} left for review one by one`;
      return `${approved}${skipped}${done.more ? " · more to approve" : ""}`;
    },
    confirmed: (done: RoundApproved): string => {
      const confirmed = done.approved.length === 1 ? "1 audit level confirmed" : `${formatCount(done.approved.length)} audit levels confirmed`;
      const skipped = done.skipped.length === 0 ? "" : ` · ${formatCount(done.skipped.length)} left for review one by one`;
      return `${confirmed}${skipped}${done.more ? " · more to confirm" : ""}`;
    },
    summary: (view: GroupRound): string => {
      if (view.round?.status === "approvable") return `The sample passed. ${notes(view.round.notes)} can be approved together`;
      if (view.round) {
        const checked = view.round.samples.filter((sample) => sample.result !== null).length;
        return `${formatCount(checked)} of ${formatCount(view.round.samples.length)} sampled notes checked, of ${notes(view.round.notes)} in the round`;
      }
      if (view.percent === 0) return "Sampling is off for this level";
      return `${notes(view.waiting)} waiting · ${view.percent}% are sampled`;
    },
  },
  waitFilter: "Asked",
  waits: { any: "Any time", long: "More than 2 days" },
  assignedFilter: "Assigned",
  anyone: "Anyone",
  mine: "Mine",
  unassigned: "Unassigned",
  sort: "Sort",
  sorts: { due: "Due date", impact: "Dollar impact" } satisfies Record<QueueSort, string>,
  impact: "Dollar impact",
  views: {
    label: "Views",
    builtin: {
      my_work: "My work",
      questions_to_send: "Questions to send",
      unassigned: "Unassigned",
      overdue: "Overdue",
      flagged: "Flagged",
    } satisfies Record<BuiltinViewKey, string>,
    save: "Save view",
    saveTitle: "Save This View",
    name: "Name",
    saveConfirm: "Save",
    manage: "Saved views",
    remove: (name: string) => `Delete ${name}`,
  },
  tableLabel: "Notes waiting for review",
  columns: {
    select: "Select",
    patient: "Patient",
    provider: "Provider",
    billed: "Billed",
    suggested: "Suggested",
    status: "Status",
    assigned: "Assigned",
    due: "Due in",
  },
  selectAll: "Select all notes on this page",
  selectRow: (name: string) => `Select ${name}`,
  stillReading: (name: string) => `${name} is still being read`,
  remind: "Remind",
  remindLabel: (name: string) => `Remind the provider about ${name}`,
  reminded: "Reminder sent",
  remindAll: (count: string) => `Remind ${count}`,
  remindedMany: (reminded: number, skipped: number): string => {
    const sent = `${formatCount(reminded)} reminded`;
    return skipped === 0 ? sent : `${sent} · ${formatCount(skipped)} skipped`;
  },
  selected: (count: string) => `${count} selected`,
  allMatch: "all match the note",
  clear: "Clear",
  approve: (count: string) => `Approve ${count}`,
  confirm: (count: string) => `Confirm ${count}`,
  approved: (count: string, left: number) => (left > 0 ? `${count} approved · ${formatCount(left)} left for review one by one` : `${count} approved`),
  approveAll: (count: string) => `Approve all ${count}`,
  confirmAll: (count: string, total: number) => (total === 1 ? "Confirm 1 audit level" : `Confirm ${count} audit levels`),
  undo: "Undo",
  reopened: (count: string) => `${count} back in the queue`,
  assign: "Assign to…",
  assignTitle: (count: number, amount: string) => (count === 1 ? "Assign 1 Note" : `Assign ${amount} Notes`),
  assignee: "Person",
  choosePerson: "Choose a person",
  nobody: "Nobody",
  assignConfirm: "Assign",
  cancel: "Cancel",
  assignedNotice: (count: string) => `${count} assigned`,
  void: (count: string) => `Void ${count}`,
  voidTitle: (count: number, amount: string) => (count === 1 ? "Void 1 Note?" : `Void ${amount} Notes?`),
  voidReason: "Reason",
  voidConfirm: (count: number, amount: string) => (count === 1 ? "Void 1 note" : `Void ${amount} notes`),
  voidReasonTooShort: "Give the reason",
  keep: "Keep",
  voidedNotice: (count: string) => `${count} voided`,
  selectionBar: "Selected notes",
  groupLabel: (due: string, seen: string) => `${due} · seen ${seen}`,
  dueToday: "Due today",
  dueTomorrow: "Due tomorrow",
  overdue: "Overdue",
  dueOn: (day: string) => `Due ${day}`,
  loading: "Loading notes",
  empty: "No notes here",
  upload: "Upload notes",
  retry: "Try again",
  dueIn: "Due in",
} as const;
