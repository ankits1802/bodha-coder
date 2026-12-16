import { logout } from "@/lib/api/auth";
import { SIGN_IN_PATH, urlFor } from "@/lib/api/client";
import { replacePage } from "@/lib/openPage";
import { oneTabAtATime, otherTabs } from "./tabs";

export type SignOutReason = "idle";

function signInPage(reason: SignOutReason | null): string {
  return reason ? urlFor(SIGN_IN_PATH, { reason }) : SIGN_IN_PATH;
}

export async function signOut(reason: SignOutReason | null = null): Promise<void> {
  otherTabs.tell({ kind: "session", user: null, practice: null, idle: reason === "idle" });
  try {
    await oneTabAtATime(logout);
  } finally {
    replacePage(signInPage(reason));
  }
}

export function signedOutElsewhere(idle: boolean): void {
  replacePage(signInPage(idle ? "idle" : null));
}
