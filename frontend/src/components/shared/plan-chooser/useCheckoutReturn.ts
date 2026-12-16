"use client";

import { useEffect } from "react";
import { endSession, refreshSession } from "@/lib/api/client";

const WEBHOOK_WAIT_MS = 4000;
const CHECKOUT_CHECKS = 8;

interface CheckoutReturn {
  done: boolean;
  billingOnly: boolean;
  subscribed: boolean;
  reload: () => void;
}

function renewSession(): void {
  refreshSession().then(
    (ok) => {
      if (!ok) endSession();
    },
    () => undefined,
  );
}

export function useCheckoutReturn({ done, billingOnly, subscribed, reload }: CheckoutReturn): void {
  useEffect(() => {
    if (!done || (subscribed && !billingOnly)) return;
    let checks = 0;
    const timer = window.setInterval(() => {
      checks += 1;
      reload();
      if (billingOnly) renewSession();
      if (checks >= CHECKOUT_CHECKS) window.clearInterval(timer);
    }, WEBHOOK_WAIT_MS);
    return () => window.clearInterval(timer);
  }, [done, billingOnly, subscribed, reload]);
}
