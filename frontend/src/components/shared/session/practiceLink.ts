"use client";

import { useEffect, useState } from "react";
import { switchPractice } from "@/lib/api/auth";
import type { User } from "@/lib/api/types";
import { MY_NOTES_PATH } from "@/lib/paths";
import { enterPractice } from "@/lib/session/practiceEntry";

export const PRACTICE_PARAM = "practice";

type LinkUser = Pick<User, "practice" | "practices">;

export function linkedPractice(user: LinkUser, search: string): string | null {
  const wanted = new URLSearchParams(search).get(PRACTICE_PARAM);
  if (!wanted || user.practice?.id === wanted) return null;
  return user.practices.some((choice) => choice.id === wanted) ? wanted : null;
}

function currentSearch(): string {
  if (typeof window === "undefined" || !window.location.pathname.startsWith(MY_NOTES_PATH)) return "";
  return window.location.search;
}

export function usePracticeLink(user: LinkUser | null): boolean {
  const wanted = user ? linkedPractice(user, currentSearch()) : null;
  const [failed, setFailed] = useState<string | null>(null);

  useEffect(() => {
    if (!wanted) return;
    let live = true;
    switchPractice(wanted).then(
      (result) => {
        if (live) enterPractice(result);
      },
      () => {
        if (live) setFailed(wanted);
      },
    );
    return () => {
      live = false;
    };
  }, [wanted]);

  return wanted !== null && failed !== wanted;
}
