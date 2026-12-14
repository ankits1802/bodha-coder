import { NOTE_TYPES } from "@/lib/noteFiles";
import type { DocsView, GoogleNamespace, PickerNamespace, PickerResponse, TokenResponse } from "./googleScripts";

export const DRIVE_FILE_SCOPE = "https://www.googleapis.com/auth/drive.file";
export const FOLDER_TYPE = "application/vnd.google-apps.folder";
const POPUP_CLOSED = "popup_closed";

export interface PickerSettings {
  client_id: string;
  api_key: string;
  app_id: string;
}

export interface DriveItem {
  id: string;
  name: string;
  mimeType: string;
}

export class GoogleWindowError extends Error {}

function grantedToken(google: GoogleNamespace, response: TokenResponse): string | null {
  if (response.error || !response.access_token) return null;
  return google.accounts.oauth2.hasGrantedAllScopes(response, DRIVE_FILE_SCOPE) ? response.access_token : null;
}

export function requestDriveToken(google: GoogleNamespace, clientId: string): Promise<string | null> {
  return new Promise((resolve, reject) => {
    const client = google.accounts.oauth2.initTokenClient({
      client_id: clientId,
      scope: DRIVE_FILE_SCOPE,
      include_granted_scopes: false,
      callback: (response) => resolve(grantedToken(google, response)),
      error_callback: (error) => (error.type === POPUP_CLOSED ? resolve(null) : reject(new GoogleWindowError(error.type))),
    });
    client.requestAccessToken();
  });
}

function textOf(value: unknown): string | null {
  return typeof value === "string" && value.length > 0 ? value : null;
}

function itemOf(picker: PickerNamespace, document: unknown): DriveItem {
  const fields = (document ?? {}) as Record<string, unknown>;
  const id = textOf(fields[picker.Document.ID]);
  const name = textOf(fields[picker.Document.NAME]);
  const mimeType = textOf(fields[picker.Document.MIME_TYPE]);
  if (!id || !name || !mimeType) throw new Error(`The Picker returned an item without an id, name or type: ${JSON.stringify(fields)}`);
  return { id, name, mimeType };
}

function pickedItems(picker: PickerNamespace, response: PickerResponse): DriveItem[] {
  const documents = response[picker.Response.DOCUMENTS];
  return Array.isArray(documents) ? documents.map((document) => itemOf(picker, document)) : [];
}

function notesView(picker: PickerNamespace, sharedDrives: boolean): DocsView {
  const view = new picker.DocsView(picker.ViewId.DOCS)
    .setIncludeFolders(true)
    .setSelectFolderEnabled(true)
    .setMimeTypes([...NOTE_TYPES, FOLDER_TYPE].join(","))
    .setMode(picker.DocsViewMode.LIST);
  return sharedDrives ? view.setEnableDrives(true) : view;
}

export function pickFromDrive(google: GoogleNamespace, settings: PickerSettings, token: string): Promise<DriveItem[] | null> {
  const { picker } = google;
  return new Promise((resolve, reject) => {
    const answer = (response: PickerResponse) => {
      const action = response[picker.Response.ACTION];
      if (action === picker.Action.PICKED) {
        try {
          resolve(pickedItems(picker, response));
        } catch (error) {
          reject(error);
        }
      } else if (action === picker.Action.CANCEL) resolve(null);
      else if (action === picker.Action.ERROR) reject(new Error("The Google Picker failed"));
    };
    new picker.PickerBuilder()
      .setAppId(settings.app_id)
      .setDeveloperKey(settings.api_key)
      .setOAuthToken(token)
      .setOrigin(window.location.origin)
      .enableFeature(picker.Feature.MULTISELECT_ENABLED)
      .addView(notesView(picker, false))
      .addView(notesView(picker, true))
      .setCallback(answer)
      .build()
      .setVisible(true);
  });
}
