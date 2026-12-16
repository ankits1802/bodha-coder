"use client";

import { useEffect, useRef, useState } from "react";
import { connectDrive, disconnectDrive, getDriveConnection, mintDriveToken } from "@/lib/api/drive";
import type { DriveConnectionView } from "@/lib/api/types";
import { DriveTokens } from "@/lib/googleDrive/driveTokens";
import { requestDriveCode } from "@/lib/googleDrive/googlePicker";
import type { GoogleNamespace } from "@/lib/googleDrive/googleScripts";
import { reportDriveFailures } from "./driveReports";

export type DriveAccount = { kind: "loading" } | { kind: "connected"; email: string } | { kind: "disconnected" };

export interface DriveConnection {
  account: DriveAccount;
  tokens: () => DriveTokens;
  connect: (google: GoogleNamespace, clientId: string) => Promise<boolean>;
  disconnect: () => Promise<void>;
  lost: () => void;
}

const LOADING: DriveAccount = { kind: "loading" };
const DISCONNECTED: DriveAccount = { kind: "disconnected" };

function accountOf(view: DriveConnectionView): DriveAccount {
  return view.connected && view.email ? { kind: "connected", email: view.email } : DISCONNECTED;
}

export function useDriveConnection(enabled: boolean): DriveConnection {
  const [account, setAccount] = useState<DriveAccount>(LOADING);
  const held = useRef<DriveTokens | null>(null);

  useEffect(() => {
    if (!enabled) return;
    let live = true;
    getDriveConnection().then(
      (view) => {
        if (live) setAccount(accountOf(view));
      },
      (error: unknown) => {
        if (!live) return;
        reportDriveFailures([error]);
        setAccount(DISCONNECTED);
      },
    );
    return () => {
      live = false;
    };
  }, [enabled]);

  function freshTokens(): DriveTokens {
    held.current = new DriveTokens(mintDriveToken);
    return held.current;
  }

  return {
    account,
    tokens: () => held.current ?? freshTokens(),
    connect: async (google, clientId) => {
      const code = await requestDriveCode(google, clientId);
      if (!code) return false;
      const view = await connectDrive(code);
      freshTokens();
      setAccount(accountOf(view));
      return view.connected;
    },
    disconnect: async () => {
      await disconnectDrive();
      freshTokens();
      setAccount(DISCONNECTED);
    },
    lost: () => {
      freshTokens();
      setAccount(DISCONNECTED);
    },
  };
}
