"use client";

import { useId, useState, type FormEvent } from "react";
import { Button } from "@/components/ui/Button";
import { Dialog } from "@/components/ui/Dialog";
import { Field } from "@/components/ui/Field";
import { InlineAlert } from "@/components/ui/InlineAlert";
import { Select } from "@/components/ui/Select";
import { useAction } from "@/hooks/useAction";
import { saveClaimDetails } from "@/lib/api/claims";
import { setNotePayer } from "@/lib/api/notes";
import type { BillingRow, ClaimDetailsInput, ClaimDetailsView, PayerOption } from "@/lib/api/types";
import { formatCalendarDay } from "@/lib/format";
import { detailsDraftFrom, detailsInputFrom, readName, validateDetails, type DetailsDraft } from "../claimDetailsModel";
import { missingLabel } from "../claimStatus";
import { stillMissing, validateVisit, visitDraftFrom, visitInputFrom, type VisitDraft } from "../claimVisitModel";
import { CLAIM_DETAILS_TEXT } from "../strings";
import { PatientSection } from "./PatientSection";
import { VisitSection } from "./VisitSection";

interface ClaimDetailsFormProps {
  row: BillingRow;
  view: ClaimDetailsView;
  payers: PayerOption[];
  onClose: () => void;
  onSaved: () => void;
}

async function persist(noteId: string, payer: string, details: ClaimDetailsInput): Promise<ClaimDetailsView> {
  if (payer) await setNotePayer(noteId, payer);
  return saveClaimDetails(noteId, details);
}

function aboutText(row: BillingRow, view: ClaimDetailsView): string | undefined {
  const words = CLAIM_DETAILS_TEXT;
  const name = readName(view);
  if (name) return words.readName(name);
  return row.patient_name ? words.about(row.patient_name, formatCalendarDay(row.service_date, "year"), row.cpt.join(", ")) : undefined;
}

export function ClaimDetailsForm({ row, view, payers, onClose, onSaved }: ClaimDetailsFormProps) {
  const missing = row.claim?.missing ?? [];
  const needsPayer = missing.includes("payer");
  const [draft, setDraft] = useState<DetailsDraft>(() => detailsDraftFrom(view));
  const [visit, setVisit] = useState<VisitDraft>(() => visitDraftFrom(view));
  const [checked, setChecked] = useState(false);
  const patientErrors = validateDetails(draft, needsPayer);
  const visitErrors = validateVisit(visit, view.visit);
  const isComplete = Object.keys(patientErrors).every((field) => field === "payer");
  const [open, setOpen] = useState(view.details === null || !isComplete);
  const save = useAction(persist);
  const formId = useId();
  const words = CLAIM_DETAILS_TEXT;
  const left = stillMissing(missing, visit);
  const change = (part: Partial<DetailsDraft>) => setDraft((current) => ({ ...current, ...part }));

  async function submit(event: FormEvent<HTMLFormElement>): Promise<void> {
    event.preventDefault();
    setChecked(true);
    if (!isComplete) setOpen(true);
    if (Object.keys(patientErrors).length > 0 || Object.keys(visitErrors).length > 0) return;
    const outcome = await save.run(row.id, needsPayer ? draft.payer : "", { ...detailsInputFrom(draft), ...visitInputFrom(visit) });
    if (outcome.ok) onSaved();
  }

  return (
    <Dialog
      open
      onClose={onClose}
      size="lg"
      title={words.title}
      description={aboutText(row, view)}
      footer={
        <>
          <Button onClick={onClose}>{words.cancel}</Button>
          <Button type="submit" form={formId} variant="primary" pending={save.pending}>
            {words.save}
          </Button>
        </>
      }
    >
      <form id={formId} noValidate onSubmit={submit} className="flex flex-col gap-5.5">
        {left.length > 0 ? <InlineAlert tone="warn">{`${words.missingLabel}: ${left.map(missingLabel).join(", ")}`}</InlineAlert> : null}
        {needsPayer ? (
          <Field label={words.payer} error={checked ? patientErrors.payer : undefined}>
            {(control) => (
              <Select
                {...control}
                value={draft.payer}
                options={[{ value: "", label: words.notChosen }, ...payers.map((payer) => ({ value: payer.id, label: payer.name }))]}
                onChange={(payer) => change({ payer })}
              />
            )}
          </Field>
        ) : null}
        <PatientSection
          draft={draft}
          errors={checked ? patientErrors : {}}
          serviceDate={row.service_date}
          complete={isComplete}
          open={open}
          onOpenChange={setOpen}
          onChange={change}
        />
        <VisitSection
          needs={view.visit}
          draft={visit}
          errors={checked ? visitErrors : {}}
          serviceDate={row.service_date}
          onChange={(part) => setVisit((current) => ({ ...current, ...part }))}
        />
        {save.error ? <InlineAlert tone="bad">{save.error}</InlineAlert> : null}
      </form>
    </Dialog>
  );
}
