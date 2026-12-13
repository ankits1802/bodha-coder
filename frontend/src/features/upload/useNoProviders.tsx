"use client";

import type { ReactNode } from "react";
import { ButtonLink } from "@/components/ui/ButtonLink";
import { setupSectionPath } from "@/lib/paths";
import { canUse } from "@/lib/roles";
import { useSession } from "@/lib/session/useSession";
import { UPLOAD_TEXT } from "./strings";

export interface NoProviders {
  empty: string;
  action: ReactNode;
}

export function useNoProviders(): NoProviders {
  const { user } = useSession();
  if (!canUse(user?.role, "setup")) return { empty: UPLOAD_TEXT.noProvidersAskAdmin, action: null };
  return {
    empty: UPLOAD_TEXT.noProviders,
    action: (
      <ButtonLink href={setupSectionPath("providers")} size="sm">
        {UPLOAD_TEXT.openSetup}
      </ButtonLink>
    ),
  };
}
