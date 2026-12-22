import type { InputHTMLAttributes } from "react";

interface CheckTargetProps extends Omit<InputHTMLAttributes<HTMLInputElement>, "type" | "className" | "onChange"> {
  label: string;
  onChange?: (extend: boolean) => void;
  spacing?: string;
}

const IN_TABLE = "-my-3 -ml-3.5";

function withShift(event: Event): boolean {
  return "shiftKey" in event && event.shiftKey === true;
}

export function CheckTarget({ label, checked = false, onChange = () => undefined, spacing = IN_TABLE, ...rest }: CheckTargetProps) {
  return (
    <label className={`${spacing} grid size-11 flex-none cursor-pointer place-items-center has-disabled:cursor-not-allowed`}>
      <input {...rest} type="checkbox" className="size-4 cursor-[inherit] accent-label pointer-coarse:size-5" aria-label={label} checked={checked} onChange={(event) => onChange(withShift(event.nativeEvent))} />
    </label>
  );
}
