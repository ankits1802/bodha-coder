import type { ComponentProps } from "react";

interface SearchFieldProps extends Omit<ComponentProps<"input">, "type"> {
  label: string;
}

export function SearchField({ label, className = "w-55", ...rest }: SearchFieldProps) {
  return (
    <label className={`flex h-9 max-w-full items-center gap-1.5 rounded-field bg-surface px-2.5 text-tertiary shadow-pop transition-shadow focus-within:shadow-field-focus pointer-coarse:min-h-11 ${className}`}>
      <svg width="13" height="13" viewBox="0 0 14 14" aria-hidden="true">
        <circle cx="6" cy="6" r="4.2" fill="none" stroke="currentColor" strokeWidth="1.5" />
        <path d="M9.2 9.2L12.5 12.5" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" />
      </svg>
      <span className="sr-only">{label}</span>
      <input
        type="search"
        placeholder={label}
        className="min-w-0 flex-1 border-0 bg-transparent text-body text-label outline-none pointer-coarse:text-input placeholder:text-tertiary"
        {...rest}
      />
    </label>
  );
}
