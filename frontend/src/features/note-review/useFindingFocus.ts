"use client";

import { useState } from "react";
import { prefersReducedMotion } from "@/lib/media";
import { nextInOrder, stepInOrder } from "./decisionFlow";

export const APPROVE_TARGET = "review-approve";
export const FINDING_KEY_ATTRIBUTE = "data-finding-key";
export const DECISION_TOGGLE = "data-decision-toggle";
const DECISION_TARGETS = [`[role="radio"][tabindex="0"]`, `[${DECISION_TOGGLE}]`];
const OPENING_PROPERTY = "grid-template-rows";

function decisionTarget(row: string): string {
  return DECISION_TARGETS.map((target) => `${row} ${target}`).join(", ");
}

export interface FindingFocus {
  currentKey: string | null;
  moveAfter: (key: string) => void;
  step: (direction: 1 | -1) => void;
  focusIn: (key: string) => void;
  reach: (key: string) => void;
}

interface Position {
  key: string | null;
}

function focusTarget(key: string | null): void {
  const row = key === null ? null : `[${FINDING_KEY_ATTRIBUTE}="${CSS.escape(key)}"]`;
  const selector = row === null ? `[data-target="${APPROVE_TARGET}"]` : decisionTarget(row);
  const element = document.querySelector<HTMLElement>(selector);
  if (!element) return;
  const shown = element.closest<HTMLElement>(`[${FINDING_KEY_ATTRIBUTE}]`) ?? element;
  if (!holdsFocus(shown)) element.focus({ preventScroll: true });
  shown.scrollIntoView({ block: "nearest" });
}

export function holdsFocus(row: HTMLElement): boolean {
  const active = document.activeElement;
  return active instanceof HTMLElement && active !== row && row.contains(active);
}

export function revealFinding(key: string): void {
  const row = document.querySelector<HTMLElement>(`[${FINDING_KEY_ATTRIBUTE}="${CSS.escape(key)}"]`);
  if (!row) return;
  row.scrollIntoView({ block: "center", behavior: prefersReducedMotion() ? "auto" : "smooth" });
  const target = row.querySelector<HTMLElement>(DECISION_TARGETS.join(", ")) ?? row;
  if (target === row) row.tabIndex = -1;
  target.focus({ preventScroll: true });
}

function openingSections(): Animation[] {
  if (typeof document.getAnimations !== "function") return [];
  return document.getAnimations().filter((animation) => "transitionProperty" in animation && animation.transitionProperty === OPENING_PROPERTY);
}

export function revealOnceOpen(key: string): void {
  const opening = openingSections();
  if (opening.length === 0) {
    revealFinding(key);
    return;
  }
  void Promise.allSettled(opening.map((animation) => animation.finished)).then(() => revealFinding(key));
}

export function currentFindingKey(order: string[], position: Position | null): string | null {
  if (position === null) return order[0] ?? null;
  if (position.key === null) return null;
  return order.includes(position.key) ? position.key : (order[0] ?? null);
}

export function useFindingFocus(order: string[], reach: (key: string) => void = () => undefined): FindingFocus {
  const [position, setPosition] = useState<Position | null>(null);
  const currentKey = currentFindingKey(order, position);

  function moveTo(key: string | null): void {
    setPosition({ key });
    if (key !== null) reach(key);
    window.requestAnimationFrame(() => focusTarget(key));
  }

  return {
    currentKey,
    moveAfter: (key) => moveTo(nextInOrder(order, key)),
    step: (direction) => moveTo(stepInOrder(order, currentKey, direction)),
    focusIn: (key) => {
      if (order.includes(key) && key !== currentKey) setPosition({ key });
    },
    reach,
  };
}
