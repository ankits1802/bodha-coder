import { Children, type ReactNode } from "react";

export function spaced(children: ReactNode): ReactNode[] {
  return Children.toArray(children).flatMap((child, index) => (index === 0 ? [child] : [" ", child]));
}
