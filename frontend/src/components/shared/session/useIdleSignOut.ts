"use client";

import { useEffect } from "react";
import { refreshSession } from "@/lib/api/client";
import type { User } from "@/lib/api/types";
import { HQ_IDLE_MINUTES, idleMinutesFor } from "@/lib/roles";
import { startIdleTimer } from "@/lib/session/idle";
import { startKeepAlive } from "@/lib/session/keepAlive";
import { signOut } from "@/lib/session/signOut";

export function useIdleSignOut(user: User | null): void {
  const minutes = user ? idleMinutesFor(user.role, user.practice?.idle_minutes) : null;

  useEffect(() => {
    if (minutes === null) return;
    const stopTimer = startIdleTimer({
      minutes,
      onIdle: () => {
        void signOut("idle");
      },
    });
    const stopRenewing = minutes < HQ_IDLE_MINUTES ? startKeepAlive({ renew: refreshSession }) : null;
    return () => {
      stopTimer();
      stopRenewing?.();
    };
  }, [minutes]);
}
