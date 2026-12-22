import type { ComponentProps, InputHTMLAttributes } from "react";
import { FIELD_CLASSES } from "./fieldStyles";

export const CONTROL = `w-full ${FIELD_CLASSES}`;

const NO_SPINNER = "[appearance:textfield] [&::-webkit-inner-spin-button]:appearance-none [&::-webkit-outer-spin-button]:appearance-none";

export function Input({ className = "", ...rest }: InputHTMLAttributes<HTMLInputElement>) {
  return <input className={`${CONTROL} h-10 px-3 ${className}`} {...rest} />;
}

export function NumberInput({ className = "", ...rest }: InputHTMLAttributes<HTMLInputElement>) {
  return <input inputMode="numeric" autoComplete="off" className={`${FIELD_CLASSES} h-10 w-16 flex-none px-2.5 text-right tabular-nums ${NO_SPINNER} ${className}`} {...rest} />;
}

export function TextArea({ className = "", ...rest }: ComponentProps<"textarea">) {
  return <textarea className={`${CONTROL} min-h-16 resize-y px-3 py-2 ${className}`} {...rest} />;
}
