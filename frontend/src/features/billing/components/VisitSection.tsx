import type { ClaimVisitNeeds } from "@/lib/api/types";
import type { VisitChange, VisitDraft, VisitErrors } from "../claimVisitModel";
import { CLAIM_DETAILS_TEXT } from "../strings";
import { DrugFields } from "./DrugFields";
import { VisitFields } from "./VisitFields";

interface VisitSectionProps {
  needs: ClaimVisitNeeds;
  draft: VisitDraft;
  errors: VisitErrors;
  serviceDate: string;
  onChange: VisitChange;
}

const HEADING = "m-0 text-headline font-semibold";

export function VisitSection({ needs, draft, errors, serviceDate, onChange }: VisitSectionProps) {
  const words = CLAIM_DETAILS_TEXT;
  const units = new Map(needs.drugs.map((drug) => [drug.code, drug.units]));
  return (
    <>
      <section aria-label={words.visitSection} className="flex flex-col gap-3.5">
        <h3 className={HEADING}>{words.visitSection}</h3>
        <VisitFields needs={needs} draft={draft} errors={errors} serviceDate={serviceDate} onChange={onChange} />
      </section>
      {draft.drugs.length > 0 ? (
        <section aria-label={words.drugsSection} className="flex flex-col gap-3.5">
          <h3 className={HEADING}>{words.drugsSection}</h3>
          {draft.drugs.map((drug) => (
            <DrugFields
              key={drug.code}
              drug={drug}
              units={units.get(drug.code) ?? 1}
              errors={errors.drugs?.[drug.code] ?? {}}
              onChange={(changed) => onChange({ drugs: draft.drugs.map((item) => (item.code === changed.code ? changed : item)) })}
            />
          ))}
        </section>
      ) : null}
    </>
  );
}
