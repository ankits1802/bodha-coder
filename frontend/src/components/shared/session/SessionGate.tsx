"use client";

import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState, type ReactNode } from "react";
import { ErrorState } from "@/components/ui/ErrorState";
import { LoadingState } from "@/components/ui/LoadingState";
import { endSession, refreshSession } from "@/lib/api/client";
import { messageOf } from "@/lib/api/errors";
import { canOpenPath, homeFor } from "@/lib/roles";
import { useSession } from "@/lib/session/useSession";
import { SHARED_TEXT } from "../strings";
import { usePracticeLink } from "./practiceLink";
import { useIdleSignOut } from "./useIdleSignOut";
import { useTabSync } from "./useTabSync";

export type SessionScope = "practice" | "hq";

interface SessionGateProps {
  scope: SessionScope;
  children: ReactNode;
}

export function SessionGate({ scope, children }: SessionGateProps) {
  const { user } = useSession();
  const router = useRouter();
  const pathname = usePathname();
  const [failure, setFailure] = useState<string | null>(null);
  const [attempt, setAttempt] = useState(0);
  const switching = usePracticeLink(user);
  const admitted = !switching && user !== null && (user.role === "hq") === (scope === "hq") && canOpenPath(user, pathname);

  useEffect(() => {
    if (user) return;
    let live = true;
    refreshSession().then(
      (ok) => {
        if (live && !ok) endSession();
      },
      (error: unknown) => {
        if (live) setFailure(messageOf(error));
      },
    );
    return () => {
      live = false;
    };
  }, [user, attempt]);

  useEffect(() => {
    if (user && !admitted && !switching) router.replace(homeFor(user));
  }, [user, admitted, switching, router]);

  useIdleSignOut(user);
  useTabSync(user);

  if (failure) {
    const retry = () => {
      setFailure(null);
      setAttempt((value) => value + 1);
    };
    return <ErrorState message={failure} retryLabel={SHARED_TEXT.retry} onRetry={retry} />;
  }
  if (!admitted) return <LoadingState label={SHARED_TEXT.loading} />;
  return <>{children}</>;
}
