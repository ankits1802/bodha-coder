import type { ProposedNote, SourceRow } from "@/lib/api/types";
import { formatCount } from "@/lib/format";

function pages(count: number): string {
  return count === 1 ? "1 page" : `${formatCount(count)} pages`;
}

function notes(count: number): string {
  return count === 1 ? "1 note" : `${formatCount(count)} notes`;
}

const PROBLEMS: Record<ProposedNote["problems"][number], string> = {
  shared_page: "A page may hold two notes",
  readings_differ: "Pages may be in the wrong note",
  pages_apart: "Pages are not together",
  other_patient: "Names another patient",
  same_visit: "Same visit as another note",
};

const CHANNELS: Record<SourceRow["channel"], string> = { upload: "Upload", email: "Email", folder: "Watched folder", ehr: "EHR" };

export const SPLIT_TEXT = {
  queue: {
    title: "Files to Split",
    file: "File",
    from: "From",
    pages: "Pages",
    status: "Status",
    channels: CHANNELS,
    found: notes,
    reading: "Reading",
    splitting: "Splitting",
    failed: "Could not be read",
    ready: "Ready to add",
    split: "Split",
    splitLabel: (name: string) => `Split ${name}`,
    add: "Add notes",
    addLabel: (name: string) => `Add the notes of ${name}`,
    change: "Change split",
    changeLabel: (name: string) => `Change the split of ${name}`,
    listFailed: "The files to split could not be loaded",
  },
  view: {
    loading: "Loading file",
    reading: "Finding the notes in this file",
    splitting: "Splitting the file",
    empty: "This file is no longer waiting to be split",
    retry: "Try again",
    back: "Back to files",
    summary: (pageCount: number, noteCount: number) => `${pages(pageCount)} · ${notes(noteCount)}`,
    actions: "File actions",
    keepWhole: "Keep as one note",
    remove: "Remove file",
    removeTitle: "Remove File",
    removing: (name: string) => `${name} will not be split or uploaded.`,
    cancel: "Cancel",
    leave: "Leave without saving the changes to this split?",
    failed: "Bodha could not find the notes in this file",
    documentFailed: "The pages could not be shown",
    split: (count: number) => (count === 1 ? "Keep as 1 note" : `Split into ${notes(count)}`),
    pageCount: pages,
  },
  note: {
    title: (number: number) => `Note ${number}`,
    pages: (runs: string, count: number) => `${count === 1 ? "Page" : "Pages"} ${runs}`,
    noPatient: "Patient not read",
    problems: PROBLEMS,
    actions: (number: number) => `Actions for note ${number}`,
    join: (number: number) => `Join with note ${number}`,
    leaveOut: "Leave out",
  },
  page: {
    caption: (page: number) => `Page ${page}`,
    open: (page: number) => `Open page ${page}`,
    close: "Close",
    actions: (page: number) => `Actions for page ${page}`,
    startHere: "Start new note here",
    startAt: (page: number) => `Start new note at page ${page}`,
    moveTo: (number: number) => `Move to note ${number}`,
    ownNote: "Make its own note",
    leaveOut: "Leave out",
  },
  leftOut: "Left Out",
  said: {
    started: (number: number, page: number) => `Note ${number} starts on page ${page}`,
    joined: (number: number) => `Joined into note ${number}`,
    moved: (page: number, number: number) => `Page ${page} is in note ${number}`,
    leftOut: (runs: string) => `Left out: page ${runs}`,
  },
  row: {
    split: "Split",
    splitLabel: (name: string) => `Split ${name}`,
    partOf: (runs: string, count: number, original: string) => `${count === 1 ? "Page" : "Pages"} ${runs} of ${original}`,
  },
} as const;
