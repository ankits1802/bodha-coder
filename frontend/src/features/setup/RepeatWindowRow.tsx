import { Button } from "@/components/ui/Button";
import { NumberInput } from "@/components/ui/Input";
import { DAYS_RANGE, VISITS_RANGE, type WindowDraft, type WindowErrors, type WindowField } from "./repeatVisitDraft";
import { SETUP_TEXT } from "./strings";

const WORDS = SETUP_TEXT.repeatVisits;
const FIELDS: readonly WindowField[] = ["visits", "days"];

interface RepeatWindowRowProps {
  row: WindowDraft;
  number: number;
  errors: WindowErrors;
  onChange: (row: WindowDraft) => void;
  onLeave: (field: WindowField) => void;
  onRemove: () => void;
}

export function RepeatWindowRow({ row, number, errors, onChange, onLeave, onRemove }: RepeatWindowRowProps) {
  const errorId = (field: WindowField) => `repeat-window-${row.id}-${field}`;
  const ranges = { visits: VISITS_RANGE, days: DAYS_RANGE };
  const labels = { visits: WORDS.visitsFor(number), days: WORDS.daysFor(number) };

  function control(field: WindowField) {
    return (
      <NumberInput
        type="number"
        min={ranges[field].min}
        max={ranges[field].max}
        aria-label={labels[field]}
        aria-invalid={errors[field] ? true : undefined}
        aria-describedby={errors[field] ? errorId(field) : undefined}
        value={row[field]}
        onChange={(event) => onChange({ ...row, [field]: event.target.value })}
        onBlur={() => onLeave(field)}
      />
    );
  }

  return (
    <li className="flex flex-col gap-1 border-t border-hairline px-4 py-2">
      <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1">
        <span className="flex flex-wrap items-center gap-x-2 gap-y-1 text-body">
          <span className="flex items-center gap-2 whitespace-nowrap">
            {control("visits")}
            <span>{WORDS.visitsWithin}</span>
          </span>
          <span className="flex items-center gap-2 whitespace-nowrap">
            {control("days")}
            <span>{WORDS.days}</span>
          </span>
        </span>
        <Button size="sm" variant="plain" aria-label={WORDS.removeFor(number)} onClick={onRemove}>
          {WORDS.remove}
        </Button>
      </div>
      {FIELDS.map((field) =>
        errors[field] ? (
          <span key={field} id={errorId(field)} className="text-footnote text-bad-text">
            {errors[field]}
          </span>
        ) : null,
      )}
    </li>
  );
}
