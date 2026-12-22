interface CheckTargetProps {
  label: string;
  checked?: boolean;
  disabled?: boolean;
  onChange?: () => void;
}

export function CheckTarget({ label, checked = false, disabled = false, onChange = () => undefined }: CheckTargetProps) {
  return (
    <label className="-my-3 -ml-3.5 grid size-11 cursor-pointer place-items-center has-disabled:cursor-not-allowed">
      <input type="checkbox" className="size-4 accent-label" aria-label={label} checked={checked} disabled={disabled} onChange={onChange} />
    </label>
  );
}
