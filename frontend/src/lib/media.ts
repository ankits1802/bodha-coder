import { chosenMotion } from "./appearance";

const REDUCED_MOTION = "(prefers-reduced-motion: reduce)";
const FINE_POINTER = "(pointer: fine)";
const WIDE_SCREEN = "(min-width: 64rem)";
const SNUG_SCREEN = "(max-width: 79.99rem)";
const LOW_TABLET = "(min-width: 64rem) and (max-width: 79.99rem) and (max-height: 49.99rem)";
const TOUCH = "(pointer: coarse)";

function matches(query: string): boolean {
  return typeof window !== "undefined" && typeof window.matchMedia === "function" && window.matchMedia(query).matches;
}

export function prefersReducedMotion(): boolean {
  const chosen = chosenMotion();
  if (chosen === "on") return true;
  if (chosen === "off") return false;
  return matches(REDUCED_MOTION);
}

export function hasFinePointer(): boolean {
  return matches(FINE_POINTER);
}

export function isWideScreen(): boolean {
  return matches(WIDE_SCREEN);
}

export function isSnugScreen(): boolean {
  return matches(SNUG_SCREEN);
}

export function isLowTablet(): boolean {
  return matches(LOW_TABLET);
}

export function isTouchScreen(): boolean {
  return matches(TOUCH);
}
