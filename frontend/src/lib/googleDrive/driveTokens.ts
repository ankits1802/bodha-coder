import { ApiError } from "@/lib/api/errors";

export const DRIVE_NOT_CONNECTED = "drive_not_connected";
const RENEW_EARLY_MS = 5 * 60_000;
const SECOND_MS = 1_000;

export interface MintedToken {
  access_token: string;
  expires_in: number;
}

export interface TokenSource {
  token(): Promise<string>;
  forget(stale: string): void;
}

interface HeldToken {
  value: string;
  renewAt: number;
}

export function isDriveDisconnected(error: unknown): boolean {
  return error instanceof ApiError && error.code === DRIVE_NOT_CONNECTED;
}

export class DriveTokens implements TokenSource {
  private held: HeldToken | null = null;
  private minting: Promise<string> | null = null;
  private ended: unknown = null;

  constructor(
    private readonly mint: () => Promise<MintedToken>,
    private readonly now: () => number = () => Date.now(),
  ) {}

  token(): Promise<string> {
    if (this.ended !== null) return Promise.reject(this.ended);
    if (this.held && this.now() < this.held.renewAt) return Promise.resolve(this.held.value);
    this.minting ??= this.renew().finally(() => {
      this.minting = null;
    });
    return this.minting;
  }

  forget(stale: string): void {
    if (this.held?.value === stale) this.held = null;
  }

  private async renew(): Promise<string> {
    try {
      const minted = await this.mint();
      this.held = { value: minted.access_token, renewAt: this.now() + minted.expires_in * SECOND_MS - RENEW_EARLY_MS };
      return minted.access_token;
    } catch (error) {
      if (isDriveDisconnected(error)) this.ended = error;
      throw error;
    }
  }
}
