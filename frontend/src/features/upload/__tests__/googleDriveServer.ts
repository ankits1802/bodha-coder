import { vi } from "vitest";
import { connectDrive, disconnectDrive, getDriveConnection, mintDriveToken } from "@/lib/api/drive";
import { DRIVE_EMAIL, TOKEN } from "./googleDriveFakes";

export const CONNECTED = { connected: true, email: DRIVE_EMAIL };
export const NOT_CONNECTED = { connected: false, email: null };
export const LIFETIME_SECONDS = 3599;

export function serveDrive({ connected = true }: { connected?: boolean } = {}): void {
  for (const call of [getDriveConnection, connectDrive, disconnectDrive, mintDriveToken]) vi.mocked(call).mockReset();
  vi.mocked(getDriveConnection).mockResolvedValue(connected ? CONNECTED : NOT_CONNECTED);
  vi.mocked(connectDrive).mockResolvedValue(CONNECTED);
  vi.mocked(disconnectDrive).mockResolvedValue(NOT_CONNECTED);
  vi.mocked(mintDriveToken).mockResolvedValue({ access_token: TOKEN, expires_in: LIFETIME_SECONDS });
}
