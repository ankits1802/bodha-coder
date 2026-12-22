import { Disclosure } from "@/components/ui/Disclosure";
import type { DetailsChange, DetailsDraft, DetailsErrors } from "../claimDetailsModel";
import { CLAIM_DETAILS_TEXT } from "../strings";
import { CoverageFields } from "./CoverageFields";
import { PatientFields } from "./PatientFields";

interface PatientSectionProps {
  draft: DetailsDraft;
  errors: DetailsErrors;
  serviceDate: string;
  complete: boolean;
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onChange: DetailsChange;
}

export function PatientSection({ draft, errors, serviceDate, complete, open, onOpenChange, onChange }: PatientSectionProps) {
  const words = CLAIM_DETAILS_TEXT;
  return (
    <Disclosure
      className="border-b"
      title={<span className="text-headline font-semibold">{words.patientSection}</span>}
      aside={complete ? <span className="font-medium text-ok-text">{words.complete}</span> : undefined}
      open={open}
      onOpenChange={onOpenChange}
    >
      <div className="grid gap-4 sm:grid-cols-2">
        <PatientFields draft={draft} errors={errors} serviceDate={serviceDate} onChange={onChange} />
        <CoverageFields draft={draft} errors={errors} onChange={onChange} />
      </div>
    </Disclosure>
  );
}
