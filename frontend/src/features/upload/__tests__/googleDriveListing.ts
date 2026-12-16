import { json } from "./googleDriveFakes";

export const FILES = "https://www.googleapis.com/drive/v3/files";

export const MY_DRIVE = () => json({ kind: "drive#file" });

export function place(folderId: string): string {
  return `${FILES}/${folderId}?fields=driveId&supportsAllDrives=true`;
}

export function listing(folderId: string, pageToken: string | null = null, sharedDrive: string | null = null): string {
  const params = new URLSearchParams({
    q: `'${folderId}' in parents and trashed = false`,
    fields: "nextPageToken,incompleteSearch,files(id,name,mimeType,size)",
    pageSize: "1000",
    supportsAllDrives: "true",
  });
  if (sharedDrive) {
    params.set("corpora", "drive");
    params.set("driveId", sharedDrive);
    params.set("includeItemsFromAllDrives", "true");
  } else params.set("corpora", "user");
  if (pageToken) params.set("pageToken", pageToken);
  return `${FILES}?${params.toString()}`;
}

export function download(id: string): string {
  return `${FILES}/${id}?alt=media&supportsAllDrives=true`;
}
