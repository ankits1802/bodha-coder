"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useState } from "react";
import { InlineAlert } from "@/components/ui/InlineAlert";
import { usePlanStatus } from "@/hooks/usePlanStatus";
import { localIsoDate } from "@/lib/dates";
import type { User } from "@/lib/api/types";
import { PLAN_PATH } from "@/lib/roles";
import { bannerFor, dismissalKey, dismissalOf, readDismissal, saveDismissal } from "./bannerModel";
import { PLAN_BANNER_TEXT } from "./strings";

interface Dismissal {
  key: string;
  value: string | null;
}

export function PlanBanner({ user }: { user: User }) {
  const pathname = usePathname();
  const admin = user.role === "admin";
  const remote = usePlanStatus(admin);
  const key = dismissalKey(user.practice?.id ?? "", user.id);
  const [dismissal, setDismissal] = useState<Dismissal>(() => ({ key, value: admin ? readDismissal(key) : null }));
  const today = localIsoDate();
  const view = remote.state.status === "success" ? bannerFor(remote.state.data) : null;
  const dismissed = dismissal.key === key ? dismissal.value : readDismissal(key);
  if (!view || pathname === PLAN_PATH) return null;
  const hiding = dismissalOf(view.kind, today);
  if (dismissed === hiding) return null;

  function dismiss(): void {
    saveDismissal(key, hiding);
    setDismissal({ key, value: hiding });
  }

  return (
    <InlineAlert
      tone={view.tone}
      action={
        <span className="flex items-center gap-4">
          <Link href={PLAN_PATH} className="font-medium text-label underline underline-offset-2">
            {view.action}
          </Link>
          <button type="button" onClick={dismiss} className="cursor-pointer text-secondary hover:text-label">
            {PLAN_BANNER_TEXT.dismiss}
          </button>
        </span>
      }
    >
      {view.text}
    </InlineAlert>
  );
}
