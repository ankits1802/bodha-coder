import { Button } from "@/components/ui/Button";
import { Input } from "@/components/ui/Input";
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
      <Input
        type="number"
        inputMode="numeric"
        min={ranges[field].min}
        max={ranges[field].max}
        aria-label={labels[field]}
        aria-invalid={errors[field] ? true : undefined}
        aria-describedby={errors[field] ? errorId(field) : undefined}
        value={row[field]}
        onChange={(event) => onChange({ ...row, [field]: event.target.value })}
        onBlur={() => onLeave(field)}
        className="w-20 text-right tabular-nums"
      />
    );
  }

  return (
    <li className="flex flex-col gap-1 border-t border-hairline px-4 py-2.5">
      <span className="flex flex-wrap items-center gap-2 text-body">
        {control("visits")}
        <span>{WORDS.visitsWithin}</span>
        {control("days")}
        <span>{WORDS.days}</span>
        <Button size="sm" variant="plain" className="ml-auto" aria-label={WORDS.removeFor(number)} onClick={onRemove}>
          {WORDS.remove}
        </Button>
      </span>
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
