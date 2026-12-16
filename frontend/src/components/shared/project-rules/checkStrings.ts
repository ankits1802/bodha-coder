import { formatCents, formatCount } from "@/lib/format";

function readNotes(notes: number): string {
  return notes === 1 ? "Check 1 read note" : `Check ${formatCount(notes)} read notes`;
}

export const CHECK_TEXT = {
  start: (notes: number, cents: number | null) => (cents === null ? readNotes(notes) : `${readNotes(notes)} · about ${formatCents(cents)}`),
  progress: (done: number, total: number) => `Checking ${formatCount(done)} of ${formatCount(total)}`,
};
