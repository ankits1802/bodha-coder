import { isSignedIn, mfaReturnPath } from "@/lib/api/auth";
import { leaveSessionToNextPage } from "@/lib/api/client";
import type { LoginResult } from "@/lib/api/types";
import { openPage } from "@/lib/openPage";
import { homeFor } from "@/lib/roles";
import { keyOf } from "./store";
import { otherTabs } from "./tabs";

export function pageAfter(result: LoginResult): string {
  return isSignedIn(result) ? homeFor(result.user) : mfaReturnPath(result);
}

export function enterPractice(result: LoginResult): void {
  if (isSignedIn(result)) {
    otherTabs.tell({ kind: "session", ...keyOf(result.user), idle: false });
    leaveSessionToNextPage();
  }
  openPage(pageAfter(result));
}
