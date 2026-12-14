import { CodeChip } from "@/components/ui/CodeChip";
import type { ProviderNotes } from "../fixSections";
import { REVIEW_TEXT } from "../strings";
import { RefinedPlan } from "./RefinedPlan";

export function ProviderNotesList({ notes }: { notes: ProviderNotes }) {
  return (
    <div className="flex flex-col gap-5">
      {notes.conditions.length > 0 ? (
        <ul aria-label={REVIEW_TEXT.fix.education} className="m-0 flex list-none flex-col gap-3.5 p-0">
          {notes.conditions.map((row) => (
            <li key={row.finding.key} className="flex flex-col gap-1">
              <span className="flex flex-wrap items-center gap-2 font-semibold text-label">
                {row.finding.title}
                {row.code ? (
                  <>
                    {" "}
                    <CodeChip code={row.code} />
                  </>
                ) : null}
              </span>
              <span className="text-body leading-relaxed text-label-soft">{row.meat}</span>
            </li>
          ))}
        </ul>
      ) : null}
      {notes.plan ? <RefinedPlan text={notes.plan} /> : null}
    </div>
  );
}
