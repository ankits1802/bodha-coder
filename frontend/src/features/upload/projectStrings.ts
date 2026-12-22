import { formatCount } from "@/lib/format";

function notes(count: number): string {
  return count === 1 ? "1 note" : `${formatCount(count)} notes`;
}

export const PROJECT_UPLOAD_TEXT = {
  newTitle: "New Project",
  moreTitle: "Upload More",
  back: "Bulk Audit",
  loading: "Loading providers",
  loadingProject: "Loading project",
  retry: "Try again",
  closed: "This project is closed.",
  form: {
    label: "Project",
    name: "Name",
    provider: "Provider",
    chooseProvider: "Choose a provider",
    codes: "Billed codes",
    everyVisit: "Every visit",
    onlyCode: (code: string) => `${code} only`,
    otherCodes: "Other codes",
    codeList: "Codes",
    from: "From",
    to: "To",
    nameMissing: "Name the project",
    datesMissing: "Choose the dates of service",
    codesMissing: "Write at least one code",
    contact: "Provider contact",
  },
  files: {
    title: "Notes",
    folder: "Choose folder",
    files: "Choose files",
    looseFiles: "Chosen files",
    listLabel: "Folders",
    notes,
    months: (count: number) => (count === 1 ? "1 month" : `${formatCount(count)} months`),
    folders: (count: number) => (count === 1 ? "1 folder" : `${formatCount(count)} folders`),
    total: (count: string, groups: string) => `${count} · ${groups}`,
    toCheck: "To Check",
    states: {
      reading: "Reading",
      ready: "Ready",
      check: (count: number) => `${formatCount(count)} to check`,
      refused: (count: number) => `${formatCount(count)} too large or unreadable`,
      uploaded: (count: number) => `${formatCount(count)} already uploaded`,
      several: (count: number) => `${formatCount(count)} to split`,
      sameVisit: (count: number) => (count === 1 ? "1 same visit" : `${formatCount(count)} same visits`),
      noCodeSet: (count: number) => `${formatCount(count)} without a code set`,
      outside: (count: number) => `${formatCount(count)} outside the codes`,
    },
    leftOut: (parts: string) => `${parts}, left out`,
  },
  start: {
    create: (count: number) => `Create and read ${notes(count)}`,
    read: (count: number) => `Read ${notes(count)}`,
  },
  open: "Open project",
} as const;
