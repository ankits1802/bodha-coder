"use client";

import { useId, useRef, useState, type KeyboardEvent } from "react";
import { localIsoDate } from "@/lib/dates";
import { formatCalendarDay } from "@/lib/format";
import { CalendarIcon } from "./date/CalendarIcon";
import { CalendarPopover } from "./date/CalendarPopover";
import { useDateText, type DateProblem } from "./date/useDateText";
import { fieldLabelId } from "./Field";
import { FIELD_CLASSES, FILTER_CLASSES } from "./fieldStyles";
import { UI_TEXT } from "./strings";
import { useFloating } from "./useFloating";

export type DatePickerVariant = "field" | "filter";

export interface DatePickerProps {
  value: string | null;
  onChange: (value: string | null) => void;
  onUnread?: (text: string) => void;
  min?: string;
  max?: string;
  today?: string;
  label?: string;
  id?: string;
  name?: string;
  disabled?: boolean;
  variant?: DatePickerVariant;
  className?: string;
  "aria-describedby"?: string;
  "aria-invalid"?: boolean;
}

const CALENDAR_HEIGHT = 380;
const CALENDAR_WIDTH = 304;
const BOXES: Record<DatePickerVariant, string> = { field: "w-full", filter: "w-37" };
const INPUTS: Record<DatePickerVariant, string> = {
  field: `${FIELD_CLASSES} h-10 w-full pr-10 pl-3`,
  filter: `${FILTER_CLASSES} w-full pr-8 pl-3`,
};
const BUTTONS: Record<DatePickerVariant, string> = { field: "right-1 size-7", filter: "right-1 size-7" };

function problemText(problem: DateProblem, min?: string, max?: string): string {
  const words = UI_TEXT.date;
  return problem === "unread" ? words.unread : words.outside(min ? formatCalendarDay(min, "year") : null, max ? formatCalendarDay(max, "year") : null);
}

export function DatePicker(props: DatePickerProps) {
  const { value, onChange, onUnread, min, max, label, id, name, disabled = false, variant = "field", className = "" } = props;
  const anchor = useRef<HTMLDivElement>(null);
  const panel = useRef<HTMLDivElement>(null);
  const button = useRef<HTMLButtonElement>(null);
  const buttonId = useId();
  const problemId = useId();
  const [localToday] = useState(() => localIsoDate());
  const float = useFloating(anchor, panel, "auto", CALENDAR_WIDTH);
  const text = useDateText(value, onChange, { min, max, onUnread });
  const words = UI_TEXT.date;
  const describedBy = [props["aria-describedby"], text.problem ? problemId : null].filter(Boolean).join(" ") || undefined;
  const naming = label
    ? { "aria-label": words.chooseFor(label) }
    : { "aria-label": words.choose, "aria-labelledby": id ? `${buttonId} ${fieldLabelId(id)}` : undefined };

  function close(): void {
    float.hide();
    button.current?.focus();
  }

  function pick(day: string): void {
    text.forget();
    close();
    if (day !== value) onChange(day);
  }

  function onFieldKey(event: KeyboardEvent<HTMLInputElement>): void {
    if (event.altKey && event.key === "ArrowDown") {
      event.preventDefault();
      float.show(CALENDAR_HEIGHT);
    } else if (event.key === "Escape" && text.editing) {
      event.preventDefault();
      event.stopPropagation();
      text.revert();
    } else if (event.key === "Enter") {
      text.settle();
    }
  }

  return (
    <div className={`${BOXES[variant]} ${className}`}>
      <div ref={anchor} className="relative">
        <input
          id={id}
          type="text"
          autoComplete="off"
          aria-label={label}
          placeholder={variant === "filter" ? label : undefined}
          aria-describedby={describedBy}
          aria-invalid={props["aria-invalid"] || text.problem !== null || undefined}
          disabled={disabled}
          value={text.shown}
          onChange={(event) => text.type(event.target.value)}
          onBlur={text.settle}
          onKeyDown={onFieldKey}
          className={`${INPUTS[variant]} tabular-nums`}
        />
        <button
          ref={button}
          id={buttonId}
          type="button"
          {...naming}
          aria-haspopup="dialog"
          aria-expanded={float.style !== null}
          disabled={disabled}
          onClick={() => (float.style ? float.hide() : float.show(CALENDAR_HEIGHT))}
          className={`absolute inset-y-0 my-auto flex cursor-pointer items-center justify-center rounded-full text-secondary hover:bg-fill-plain-hover disabled:cursor-not-allowed disabled:text-quaternary ${BUTTONS[variant]}`}
        >
          <CalendarIcon />
        </button>
        {name ? <input type="hidden" name={name} value={value ?? ""} /> : null}
        {float.style ? (
          <CalendarPopover
            value={value}
            today={props.today ?? localToday}
            min={min}
            max={max}
            style={float.style}
            panelRef={panel}
            onPick={pick}
            onClose={close}
          />
        ) : null}
      </div>
      {text.problem ? (
        <span id={problemId} className="mt-1.5 block text-footnote text-bad-text">
          {problemText(text.problem, min, max)}
        </span>
      ) : null}
    </div>
  );
}
