"use client";

import { useEffect } from "react";

const MAIN_BUTTON = 0;

function holdThePage(event: BeforeUnloadEvent): void {
  event.preventDefault();
}

function leavesThePage(event: MouseEvent): boolean {
  if (event.defaultPrevented || event.button !== MAIN_BUTTON || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return false;
  const link = event.target instanceof Element ? event.target.closest("a[href]") : null;
  if (!(link instanceof HTMLAnchorElement) || link.target === "_blank" || link.hasAttribute("download")) return false;
  return link.origin === window.location.origin && link.pathname !== window.location.pathname;
}

export function useLeaveGuard(question: string): void {
  useEffect(() => {
    function askFirst(event: MouseEvent): void {
      if (!leavesThePage(event) || window.confirm(question)) return;
      event.preventDefault();
      event.stopPropagation();
    }
    window.addEventListener("beforeunload", holdThePage);
    document.addEventListener("click", askFirst, true);
    return () => {
      window.removeEventListener("beforeunload", holdThePage);
      document.removeEventListener("click", askFirst, true);
    };
  }, [question]);
}
