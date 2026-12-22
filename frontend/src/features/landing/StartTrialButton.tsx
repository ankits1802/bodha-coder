import { ButtonLink } from "@/components/ui/ButtonLink";
import type { ButtonSize } from "@/components/ui/buttonStyles";
import { SIGN_UP_PATH } from "@/lib/api/auth";

interface StartTrialButtonProps {
  label: string;
  size?: ButtonSize;
  variant?: "primary" | "secondary";
}

export function StartTrialButton({ label, size = "lg", variant = "primary" }: StartTrialButtonProps) {
  return (
    <ButtonLink href={SIGN_UP_PATH} variant={variant} size={size} shape="pill">
      {label}
    </ButtonLink>
  );
}
