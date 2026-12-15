import { formatCount } from "@/lib/format";

function notes(count: number): string {
  return count === 1 ? "1 note" : `${formatCount(count)} notes`;
}

export const BATCH_VOID_TEXT = {
  reason: "Reason",
  reasons: {
    uploaded_by_mistake: "Uploaded by mistake",
    wrong_provider_or_date: "Wrong provider or date",
    uploaded_twice: "Uploaded twice",
  },
  cancel: "Cancel",
  submit: (count: number) => `Void ${notes(count)}`,
  submitUncounted: "Void notes",
  counting: "Counting the notes to void",
  retry: "Try again",
  approved: (count: number) => (count === 1 ? "1 note is approved and will be voided" : `${notes(count)} are approved and will be voided`),
  kept: {
    exported: (count: number) =>
      count === 1 ? "1 note is already exported and will not be voided" : `${notes(count)} are already exported and will not be voided`,
    reading: (count: number) => (count === 1 ? "1 note is being read and will not be voided" : `${notes(count)} are being read and will not be voided`),
    provider_request: (count: number) =>
      count === 1 ? "1 note has an open provider request and will not be voided" : `${notes(count)} have an open provider request and will not be voided`,
  },
  voided: (count: number) => `${notes(count)} voided`,
  alreadyVoided: "This batch is already voided",
  refused: {
    reading: (count: number) => (count === 1 ? "1 note is being read and was not voided" : `${notes(count)} are being read and were not voided`),
    provider_request: (count: number) =>
      count === 1 ? "1 note has an open provider request and was not voided" : `${notes(count)} have an open provider request and were not voided`,
    exported: (count: number) =>
      count === 1 ? "1 note is already exported and was not voided" : `${notes(count)} are already exported and were not voided`,
  },
} as const;
