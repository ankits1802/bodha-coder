import { request } from "./client";
import type { DriveAccessView, DriveConnectionView } from "./types";

const CONNECTION = "/api/drive/connection";

export function getDriveConnection(): Promise<DriveConnectionView> {
  return request<DriveConnectionView>(CONNECTION);
}

export function connectDrive(code: string): Promise<DriveConnectionView> {
  return request<DriveConnectionView>(CONNECTION, { method: "POST", body: { code } });
}

export function disconnectDrive(): Promise<DriveConnectionView> {
  return request<DriveConnectionView>(CONNECTION, { method: "DELETE" });
}

export function mintDriveToken(): Promise<DriveAccessView> {
  return request<DriveAccessView>(`${CONNECTION}/access-token`);
}
