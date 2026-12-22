import Link from "next/link";
import type { ComponentProps, ReactNode } from "react";
import { buttonClasses, type ButtonShape, type ButtonSize, type ButtonVariant } from "./buttonStyles";

interface ButtonLinkProps extends Omit<ComponentProps<typeof Link>, "className"> {
  variant?: ButtonVariant;
  size?: ButtonSize;
  shape?: ButtonShape;
  className?: string;
  children: ReactNode;
}

export function ButtonLink({ variant = "secondary", size = "md", shape = "control", className = "", children, ...rest }: ButtonLinkProps) {
  return (
    <Link className={buttonClasses(variant, size, className, shape)} {...rest}>
      {children}
    </Link>
  );
}
