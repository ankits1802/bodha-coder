"use client";

import { useCallback, useState } from "react";
import { isSnugScreen } from "@/lib/media";

const STORAGE_KEY = "bodha.sidebar.collapsed";

function storedChoice(): boolean {
  try {
    const stored = typeof window === "undefined" ? null : window.localStorage.getItem(STORAGE_KEY);
    return stored === null ? isSnugScreen() : stored === "true";
  } catch {
    return false;
  }
}

function remember(collapsed: boolean): void {
  try {
    window.localStorage.setItem(STORAGE_KEY, String(collapsed));
  } catch {
    return;
  }
}

export function useSidebarCollapsed(): { collapsed: boolean; toggle: () => void } {
  const [collapsed, setCollapsed] = useState(storedChoice);
  const toggle = useCallback(() => {
    setCollapsed((current) => {
      remember(!current);
      return !current;
    });
  }, []);
  return { collapsed, toggle };
}
