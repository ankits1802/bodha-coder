"use client";

import { useEffect, useState } from "react";
import { ApiError, messageOf } from "@/lib/api/errors";
import { discoverSso } from "@/lib/api/sso";
import type { SsoDiscovery } from "@/lib/api/types";

export const DISCOVERY_DELAY_MS = 400;
const TOO_MANY = 429;
const EMAIL = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;
export const NO_SSO: SsoDiscovery = { mode: "none", start_url: null };

interface Found {
  email: string;
  discovery: SsoDiscovery;
  error: string | null;
}

interface SsoLookup {
  discovery: SsoDiscovery;
  error: string | null;
}

const NOTHING_FOUND: SsoLookup = { discovery: NO_SSO, error: null };

function refusalText(error: unknown): string | null {
  return error instanceof ApiError && error.status === TOO_MANY ? messageOf(error) : null;
}

export function useSsoDiscovery(email: string): SsoLookup {
  const [found, setFound] = useState<Found | null>(null);
  const address = email.trim().toLowerCase();

  useEffect(() => {
    if (!EMAIL.test(address)) return;
    let live = true;
    const timer = window.setTimeout(() => {
      discoverSso(address).then(
        (discovery) => {
          if (live) setFound({ email: address, discovery, error: null });
        },
        (error: unknown) => {
          if (live) setFound({ email: address, discovery: NO_SSO, error: refusalText(error) });
        },
      );
    }, DISCOVERY_DELAY_MS);
    return () => {
      live = false;
      window.clearTimeout(timer);
    };
  }, [address]);

  return found?.email === address ? found : NOTHING_FOUND;
}
