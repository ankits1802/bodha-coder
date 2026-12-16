"use client";

import { useEffect } from "react";
import type { User } from "@/lib/api/types";
import { reloadPage } from "@/lib/openPage";
import { signedOutElsewhere } from "@/lib/session/signOut";
import { keyOf, sameKey } from "@/lib/session/store";
import { otherTabs } from "@/lib/session/tabs";

export function useTabSync(user: User | null): void {
  const { user: userId, practice } = keyOf(user);

  useEffect(() => {
    if (userId === null) return;
    const own = { user: userId, practice };
    otherTabs.tell({ kind: "session", ...own, idle: false });
    return otherTabs.hear((news) => {
      if (news.kind !== "session") return;
      if (news.user === null) signedOutElsewhere(news.idle);
      else if (!sameKey(news, own)) reloadPage();
    });
  }, [userId, practice]);
}
