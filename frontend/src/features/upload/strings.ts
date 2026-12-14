import { formatCount } from "@/lib/format";

function files(count: number): string {
  return count === 1 ? "1 file" : `${formatCount(count)} files`;
}

function notes(count: number): string {
  return count === 1 ? "1 note" : `${formatCount(count)} notes`;
}

export const UPLOAD_TEXT = {
  title: "Upload notes",
  loading: "Loading providers",
  retry: "Try again",
  noProviders: "Add a provider in Practice setup first.",
  noProvidersAskAdmin: "No providers yet. Ask an admin to add one.",
  openSetup: "Open Practice setup",
  plan: {
    label: "All files",
    provider: "Provider for all",
    chooseProvider: "Choose a provider",
    mixed: "Several",
    date: "Date of service for all",
    place: "Place of service for all",
    choosePlace: "Choose a place",
    payer: "Payor for all",
    recommended: "Recommended",
    visitType: "Visit type",
    placeOption: (name: string, code: string) => `${name} (${code})`,
    providerOption: (name: string, credential: string) => `${name}, ${credential}`,
  },
  files: {
    label: "Files",
    count: files,
    ready: (count: number) => `${formatCount(count)} ready`,
    check: (count: number) => `${formatCount(count)} to check`,
    fix: (count: number) => `${formatCount(count)} to fix`,
    duplicate: (count: number) => (count === 1 ? "1 duplicate" : `${formatCount(count)} duplicates`),
    uploaded: (count: number) => `${formatCount(count)} already uploaded`,
    sameVisit: (count: number) => (count === 1 ? "1 same visit" : `${formatCount(count)} same visits`),
    refused: (count: number) => `${formatCount(count)} left out`,
    noCodeSet: (count: number) => `${formatCount(count)} without a code set`,
    noCodes: (count: number) => `${formatCount(count)} without codes`,
    reading: (count: number) => `Reading ${files(count)}`,
    announce: (total: number, ready: number, check: number, fix: number) =>
      `${files(total)}: ${formatCount(ready)} ready, ${formatCount(check)} to check, ${formatCount(fix)} to fix`,
    confirmAll: (count: number) => `Confirm all ${formatCount(count)}`,
    add: "Add files",
    drop: "Drop visit notes here",
    formats: "PDF or Word (.docx), as many as you like",
    dropMore: "Drop more PDF or Word notes here",
    addMore: "Add more files",
    choose: "Choose files",
    onlyNotes: (names: string) => `Only PDF and Word (.docx) files can be added. Skipped: ${names}`,
    onlyNotesCount: (count: number) => `Only PDF and Word (.docx) files can be added. ${files(count)} skipped.`,
    previewFailed: (count: number) =>
      count === 1 ? "1 file could not be read. Choose its provider, date and place." : `${files(count)} could not be read. Choose the provider, date and place for each.`,
    tooLarge: (name: string) => `${name} is too large to upload`,
    overLimit: (size: string, limit: number) => `Too large: ${size}, limit ${formatCount(limit)} MB`,
    olderVisitRules: (day: string) => `Visit levels before ${day} follow the older E/M rules`,
    noCodeSetBefore: (day: string) => `No code set for dates of service before ${day}`,
    noCodeSetAfter: (day: string) => `No code set for dates of service after ${day}`,
  },
  table: {
    patient: "Patient",
    provider: "Provider",
    date: "Date of service",
    place: "Place",
    payer: "Payor",
    billed: "Billed codes",
    visitType: "Visit type",
    status: "Status",
    remove: "Remove",
  },
  row: {
    readFromNote: "Read from note",
    billedLabel: (name: string) => `Billed codes for ${name}`,
    visitLabel: (name: string) => `Visit type for ${name}`,
    providerLabel: (name: string) => `Provider for ${name}`,
    dateLabel: (name: string) => `Date of service for ${name}`,
    placeLabel: (name: string) => `Place of service for ${name}`,
    payerLabel: (name: string) => `Payor for ${name}`,
    chooseProvider: "Choose",
    choosePlace: "Choose",
    confirm: "Confirm",
    confirmLabel: (name: string) => `Confirm provider, date and place for ${name}`,
    removeLabel: (name: string) => `Remove ${name}`,
    automatic: "Automatic",
    optional: "Optional",
    invalid: (codes: string) => `Not valid codes: ${codes}`,
    sameAsAbove: "Same file as above",
    keep: "Keep",
    keepLabel: (name: string) => `Keep ${name}`,
    sameVisitAs: "Same visit as",
    uploadAnyway: "Upload anyway",
    uploadAnywayLabel: (name: string) => `Upload anyway, ${name}`,
  },
  payer: {
    none: "None",
    suggested: "Suggested",
    all: "All payors",
  },
  status: {
    ready: "Ready",
    check: "Check",
    fix: "Fix code",
    duplicate: "Duplicate",
    uploaded: "Already uploaded",
    sameVisit: "Same visit",
    refused: "Left out",
    noCodeSet: "No code set",
    noCodes: "Optional",
  },
  bar: {
    ready: (count: number) => `${notes(count)} ready`,
    start: (count: number) => `Start reading ${notes(count)}`,
    needsPlacement: (count: number) =>
      count === 1 ? "1 file needs a provider, date and place" : `${files(count)} need a provider, date and place`,
    needsCheck: (count: number) => `${files(count)} to check`,
    needsFix: (count: number) => (count === 1 ? "1 file has a code to fix" : `${files(count)} have a code to fix`),
    show: "Show",
  },
  history: {
    title: "Recent uploads",
    loading: "Loading uploads",
    empty: "No uploads yet",
    retry: "Try again",
    tableLabel: "Recent uploads",
    columns: { uploaded: "Uploaded", provider: "Provider", seen: "Date of service", place: "Place", by: "By", notes: "Notes", status: "Status" },
    openBatch: (provider: string, day: string) => `Open ${provider}, ${day} in the review queue`,
    read: "Read",
    reading: (count: string) => `${count} being read`,
    failed: (count: string) => `${count} could not be read`,
    actions: "Actions",
    actionsFor: (provider: string, day: string) => `Actions for ${provider}, ${day}`,
    openInQueue: "Open in the review queue",
    voidBatch: "Void batch…",
  },
  voidBatch: {
    title: (day: string) => `Void the batch of ${day}?`,
    facts: (provider: string, count: number, day: string, by: string) =>
      by ? `${provider} · ${notes(count)} · uploaded ${day} by ${by}` : `${provider} · ${notes(count)} · uploaded ${day}`,
    reason: "Reason",
    reasons: {
      uploaded_by_mistake: "Uploaded by mistake",
      wrong_provider_or_date: "Wrong provider or date",
      uploaded_twice: "Uploaded twice",
    },
    cancel: "Cancel",
    submit: (count: number) => `Void ${notes(count)}`,
    approved: (count: number) =>
      count === 1 ? "1 note is approved and will be voided" : `${notes(count)} are approved and will be voided`,
    exported: (count: number) =>
      count === 1
        ? "1 note is already exported and will not be voided"
        : `${notes(count)} are already exported and will not be voided`,
    voided: (count: number) => `${notes(count)} voided`,
    alreadyVoided: "This batch is already voided",
    refused: {
      reading: (count: number) =>
        count === 1 ? "1 note is being read and was not voided" : `${notes(count)} are being read and were not voided`,
      provider_request: (count: number) =>
        count === 1
          ? "1 note has an open provider request and was not voided"
          : `${notes(count)} have an open provider request and were not voided`,
      exported: (count: number) =>
        count === 1
          ? "1 note is already exported and was not voided"
          : `${notes(count)} are already exported and were not voided`,
    },
  },
  sending: {
    title: "Sending notes",
    progressLabel: "Notes sent",
    progress: (sent: number, total: number) => `${formatCount(sent)} of ${formatCount(total)} sent`,
    leave: "Stop sending notes and leave this page?",
  },
  done: {
    title: "Upload complete",
    accepted: (count: number) => (count === 1 ? "1 note is being read." : `${notes(count)} are being read.`),
    batches: (count: number) => (count === 1 ? "1 batch" : `${formatCount(count)} batches`),
    duplicates: (names: string) => `Already uploaded: ${names}`,
    duplicateCount: (count: number) => (count === 1 ? "1 file was already uploaded." : `${files(count)} were already uploaded.`),
    sameVisits: (names: string) => `Same visit, left out: ${names}`,
    sameVisitCount: (count: number) => (count === 1 ? "1 file was left out as the same visit." : `${files(count)} were left out as the same visit.`),
    refused: (name: string, reason: string) => `${name} · ${reason}`,
    refusedCount: (count: number) => (count === 1 ? "1 file was left out." : `${files(count)} were left out.`),
    today: "Go to Today",
    queue: "Open in the review queue",
    more: "Upload more",
  },
  drive: {
    button: "Google Drive",
    picked: "Google Drive",
    folder: (name: string) => `Google Drive · ${name}`,
    progressLabel: "Notes fetched from Google Drive",
    progress: (done: number, total: number) => `Fetching ${formatCount(done)} of ${formatCount(total)} from Google Drive`,
    line: (name: string, reason: string) => `${name} · ${reason}`,
    skip: {
      googleFile: "Google Docs file, not PDF or Word",
      notNote: "Not PDF or Word",
      folder: "Folder inside the folder",
    },
    skippedCount: (count: number) => (count === 1 ? "1 file from Google Drive was skipped, not PDF or Word." : `${files(count)} from Google Drive were skipped, not PDF or Word.`),
    fail: {
      refused: "Google Drive refused access",
      missing: "Not found in Google Drive",
      failed: "Could not be fetched from Google Drive",
    },
    failedCount: (count: number) => (count === 1 ? "1 file could not be fetched from Google Drive." : `${files(count)} could not be fetched from Google Drive.`),
    closedFolder: (names: string) => `Open the folder and select its files: ${names}`,
    popup: "The Google window could not open. Allow pop-ups for this site and try again.",
    unavailable: "Google Drive could not be opened. Try again.",
  },
} as const;
