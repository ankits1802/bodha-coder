export type ButtonVariant = "primary" | "secondary" | "plain" | "danger";
export type ButtonSize = "sm" | "md" | "lg";
export type ButtonShape = "control" | "pill";

const BASE =
  "inline-flex items-center justify-center gap-1.5 font-semibold tracking-snug whitespace-nowrap transition-[background-color,box-shadow,transform] duration-120 motion-safe:active:not-disabled:not-aria-disabled:scale-[0.975] disabled:cursor-not-allowed aria-disabled:cursor-not-allowed pointer-coarse:min-h-11";

const VARIANTS: Record<ButtonVariant, string> = {
  primary:
    "bg-primary text-white shadow-button-primary hover:bg-primary-hover disabled:bg-primary-off disabled:text-on-primary-off disabled:shadow-none aria-disabled:bg-primary-off aria-disabled:text-on-primary-off aria-disabled:shadow-none",
  secondary:
    "bg-surface text-label shadow-button hover:bg-row-selected disabled:text-tertiary disabled:hover:bg-surface aria-disabled:text-tertiary aria-disabled:hover:bg-surface",
  plain:
    "bg-transparent text-label hover:bg-fill-plain-hover disabled:text-tertiary disabled:hover:bg-transparent aria-disabled:text-tertiary aria-disabled:hover:bg-transparent",
  danger:
    "bg-surface text-bad-text shadow-button-danger hover:bg-bad-hover disabled:text-tertiary disabled:hover:bg-surface aria-disabled:text-tertiary aria-disabled:hover:bg-surface",
};

const SIZES: Record<ButtonSize, string> = {
  sm: "h-9 px-3.5 text-body",
  md: "h-10 px-4 text-body-lg",
  lg: "h-12 px-6 text-input",
};

const PHONE_PILL = "rounded-field max-sm:rounded-full";

function cornerOf(size: ButtonSize, shape: ButtonShape): string {
  if (shape === "pill") return "rounded-full";
  return size === "lg" ? PHONE_PILL : "rounded-field";
}

export function buttonClasses(
  variant: ButtonVariant = "secondary",
  size: ButtonSize = "md",
  extra = "",
  shape: ButtonShape = "control",
): string {
  return [BASE, cornerOf(size, shape), VARIANTS[variant], SIZES[size], extra].filter(Boolean).join(" ");
}
