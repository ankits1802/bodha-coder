"use client";

import { useEffect, useRef } from "react";
import { useAction } from "@/hooks/useAction";
import { useQueryParams } from "@/hooks/useQueryParams";

export const PAYPAL_RETURN = "paypal";
const SETUP_TOKEN = "approval_token_id";
const SESSION = "approval_session_id";
const STATE = "state";
const DONE = "done";

export interface PayPalReturn {
  pending: boolean;
  error: string | null;
}

export function usePayPalReturn(confirm: (setupToken: string, state: string) => Promise<void>): PayPalReturn {
  const query = useQueryParams();
  const returned = query.get("checkout") === PAYPAL_RETURN;
  const setupToken = query.get(SETUP_TOKEN);
  const state = query.get(STATE);
  const saving = useAction(confirm);
  const started = useRef(false);
  const { run } = saving;
  const { update } = query;

  useEffect(() => {
    if (!returned || !setupToken || !state || started.current) return;
    started.current = true;
    void run(setupToken, state).then((outcome) => {
      if (outcome.ok) update({ checkout: DONE, [SETUP_TOKEN]: null, [SESSION]: null, [STATE]: null });
    });
  }, [returned, setupToken, state, run, update]);

  return { pending: saving.pending, error: saving.error };
}
