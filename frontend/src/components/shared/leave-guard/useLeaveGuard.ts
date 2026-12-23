"use client";

import { useEffect } from "react";
import { holdPage, letPageGo, mayLeaveOn } from "./leaveGuard";

const MAIN_BUTTON = 0;
const MARK = "bodhaLeaveGuard";
const ORIGIN = "origin";
const SENTINEL = "sentinel";

type EntryState = Record<string, unknown>;

function holdTheTab(event: BeforeUnloadEvent): void {
  event.preventDefault();
}

function leavesThePage(event: MouseEvent): boolean {
  if (event.defaultPrevented || event.button !== MAIN_BUTTON || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return false;
  const link = event.target instanceof Element ? event.target.closest("a[href]") : null;
  if (!(link instanceof HTMLAnchorElement) || link.target === "_blank" || link.hasAttribute("download")) return false;
  return link.origin === window.location.origin && link.pathname !== window.location.pathname;
}

function entryState(state: unknown): EntryState {
  return typeof state === "object" && state !== null ? (state as EntryState) : {};
}

function markOf(state: unknown): unknown {
  return entryState(state)[MARK];
}

function holdBack(): void {
  const state = entryState(window.history.state);
  if (state[MARK] === SENTINEL) return;
  window.history.replaceState({ ...state, [MARK]: ORIGIN }, "", window.location.href);
  window.history.pushState({ ...state, [MARK]: SENTINEL }, "", window.location.href);
}

export function useLeaveGuard(question: string | null): void {
  useEffect(() => {
    if (question === null) return;
    const release = holdPage(question, stop);
    function askFirst(event: MouseEvent): void {
      if (!leavesThePage(event) || mayLeaveOn(event)) return;
      event.preventDefault();
      event.stopPropagation();
    }
    function askOnBack(event: PopStateEvent): void {
      if (markOf(event.state) !== ORIGIN) return;
      if (!mayLeaveOn(event)) {
        holdBack();
        return;
      }
      letPageGo();
      window.history.back();
    }
    function stop(): void {
      release();
      window.removeEventListener("beforeunload", holdTheTab);
      window.removeEventListener("popstate", askOnBack);
      document.removeEventListener("click", askFirst, true);
    }
    holdBack();
    window.addEventListener("beforeunload", holdTheTab);
    window.addEventListener("popstate", askOnBack);
    document.addEventListener("click", askFirst, true);
    return stop;
  }, [question]);
}
